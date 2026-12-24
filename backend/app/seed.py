"""맥락 DB와 데모 문서를 넣는다. 여러 번 실행해도 같다.  실행: python -m app.seed

데모 문서에서 무엇이 진짜이고 무엇이 예시인지 단계마다 남긴다.
- 전처리, 맥락 검색, 근거 검증: 이 서버에서 실제로 실행한다 (live)
- 탐지: tank-day는 공모전 때 저장한 Gemini 4 Carbon의 실제 출력(recorded), 나머지는 손으로 쓴 예시(example)
- 판결: 모두 손으로 쓴 예시다. 저장해 둔 실제 판결 출력이 없다
- festival: 모델 키 없이 파이프라인을 실제로 돌린 결과다. 탐지와 판결이 실패한 모습을 보여 준다
"""

import json
import os
import shutil
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import repository
from app.config import BACKEND, Settings, get_settings
from app.db import SessionLocal
from app.models import Job, Review, ReviewStage
from app.pipeline import finalize, prepare
from s4_retrieve import store
from s4_retrieve.embed import NgramEmbedder
from s4_retrieve.load import load_context
from s4_retrieve.retriever import retrieve
from s5_judge.inputs import parse_candidates, parse_evidence
from s5_judge.verify import verify
from s6_approval.service import decide

SAMPLES = BACKEND / "samples"
REQUESTER, REVIEWER = "마케팅팀 (예시)", "브랜드관리팀장 (예시)"
MODEL_KEYS = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY")


def seed(session: Session, settings: Settings) -> list[str]:
    load_context(session)
    store.embed_missing(session, NgramEmbedder())
    added = []
    for sample in json.loads((SAMPLES / "samples.json").read_text(encoding="utf-8")):
        if session.scalar(select(Review.id).where(Review.sample_key == sample["key"])):
            continue
        review = _create(session, sample, settings)
        if sample.get("run_pipeline"):
            session.add(Job(review_id=review.id))
            session.commit()
            _run_without_keys(settings)
        else:
            _fill_stages(session, review, sample, settings)
            finalize(session, review)
            session.commit()
        if d := sample.get("decision"):
            session.refresh(review)
            decide(session, review.id, d["action"], REVIEWER, d["comment"], review.analysis_no)
        added.append(sample["key"])
    return added


def _create(session: Session, sample: dict, settings: Settings) -> Review:
    review = Review(
        title=sample["title"],
        requester=REQUESTER,
        file_name=sample["file"],
        copy_text=sample["text"],
        post_date=date.fromisoformat(sample["post_date"]),
        channel=sample["channel"],
        sample_key=sample["key"],
    )
    if parent := sample.get("parent"):
        before = session.scalars(select(Review).where(Review.sample_key == parent)).one()
        review.parent_id, review.revision = before.id, before.revision + 1
    repository.create_review(session, review, enqueue=False)
    source = SAMPLES / sample["file"]
    folder = Path(settings.storage_dir) / str(review.id)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, folder / f"source{source.suffix}")
    return review


def _fill_stages(session: Session, review: Review, sample: dict, settings: Settings) -> None:
    root = Path(settings.storage_dir)
    source = next((root / str(review.id)).glob("source.*"))
    detect = json.loads((SAMPLES / f"{sample['key']}.detect.json").read_text(encoding="utf-8"))
    if "candidates" in detect and isinstance(detect["candidates"], dict):  # tank-day: 공모전 때 저장한 실행 기록 형식
        detect = {**detect["candidates"], "trace": detect["trace"]}
        detect["ocr_texts"] = [t["text"] for p in detect["pages"] for t in p["texts"]]
    document = prepare(source, root, str(review.id), settings.max_pdf_pages)
    evidence = retrieve(
        session,
        {
            "text": review.copy_text,
            "ocr_texts": detect["ocr_texts"],
            "candidates": detect["candidates"],
            "post_date": review.post_date,
            "target_country": review.target_country,
        },
        NgramEmbedder(),
    )
    verdict = verify(
        raw=sample["judge"],
        meta_channel=review.channel,
        upload_id=str(review.id),
        candidates=parse_candidates(detect),
        evidence=parse_evidence(evidence),
        model="손으로 쓴 예시",
        effort="none",
    ).model_dump(mode="json")
    values = {
        "preprocess": ("done", "live", document, f"{len(document['pages'])}쪽"),
        "ocr": ("skipped", "live", {"texts": []}, "데모 문서라 탐지 결과의 글자를 씀"),
        "detect": ("done", sample["detect_source"], detect, f"요소 {len(detect['candidates'])}개"),
        "retrieve": ("done", "live", evidence, f"근거 {len(evidence['evidence'])}건"),
        "judge": ("done", "example", verdict, verdict["overall"]),
    }
    for key, (status, origin, output, note) in values.items():
        stage = session.get(ReviewStage, (review.id, key))
        stage.status, stage.source, stage.output, stage.detail = status, origin, output, note
        stage.finished_at = func.now()
    session.flush()


def _run_without_keys(settings: Settings) -> None:
    from app.worker import run_once

    saved = {k: os.environ.pop(k) for k in MODEL_KEYS if k in os.environ}
    try:
        run_once(settings.model_copy(update={"embedder": "ngram"}))
    finally:
        os.environ.update(saved)


if __name__ == "__main__":
    with SessionLocal() as s:
        print("데모 문서:", seed(s, get_settings()) or "이미 있음")
