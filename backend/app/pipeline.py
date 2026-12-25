"""②~⑤ 단계를 차례로 돌리고 단계마다 결과를 저장한다.

- 끝난 단계는 건너뛴다. 그래서 중간에 실패하거나 워커가 죽어도 그 단계부터 이어 간다.
- ② 글자 읽기와 ③ 탐지는 서로 기다리지 않으므로 함께 돌린다.
- 여러 번 해도 안 되는 단계는 failed로 남기고 다음으로 간다. 보지 못한 부분이 있으면 판결은
  절대 '특이 위험 미발견'이 되지 않는다(_guard). 예외는 ② 전처리다. 파일을 못 읽으면 분석할 것이 없다.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path

import structlog
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app import queue
from app.config import Settings
from app.models import ApprovalEvent, Job, Review, ReviewStage
from s2_preprocess import preprocess, run_document_ocr
from s3_detect.detect import DetectPage, assemble, dedupe_texts, detect_page
from s4_retrieve import store
from s4_retrieve.embed import get_embedder
from s4_retrieve.retriever import ocr_texts_from, retrieve
from s5_judge.judge import JudgeMeta, fallback_verdict, judge
from shared.llm import submit

log = structlog.get_logger()

SYSTEM = "SOS"
SETTLED = ("done", "degraded", "failed", "skipped")
GROUPS = (("preprocess",), ("ocr", "detect"), ("retrieve",), ("judge",))
# 이 단계를 다시 하면 함께 다시 해야 하는 단계
DOWNSTREAM = {
    "preprocess": ("preprocess", "ocr", "detect", "retrieve", "judge"),
    "ocr": ("ocr", "retrieve", "judge"),
    "detect": ("detect", "retrieve", "judge"),
    "retrieve": ("retrieve", "judge"),
    "judge": ("judge",),
}
NO_RISK = "특이 위험 미발견"
NEEDS_REVIEW = "추가 검토 필요"


class Postponed(Exception):
    """단계가 실패해 잠시 뒤 다시 한다."""


class Pipeline:
    def __init__(self, job: Job, settings: Settings, sessions: sessionmaker[Session]):
        self.job_id, self.attempt, self.review_id = job.id, job.attempts, job.review_id
        self.settings, self.sessions = settings, sessions
        self.root = Path(settings.storage_dir)
        self.lock = threading.Lock()
        self.log = log.bind(review_id=str(job.review_id), job_id=job.id)

    # ---- 실행 -------------------------------------------------------------

    def run(self) -> None:
        for group in GROUPS:
            todo = [k for k in group if self._stage(k).status not in SETTLED]
            if len(todo) == 1:
                self._run_stage(todo[0])
            elif todo:
                with ThreadPoolExecutor(max_workers=len(todo)) as pool:
                    futures = [submit(pool, self._run_stage, k) for k in todo]
                # 한쪽이 실패해도 다른 쪽 결과는 이미 저장됐다
                if errors := [e for f in futures if (e := f.exception())]:
                    raise next((e for e in errors if not isinstance(e, Postponed)), errors[0])
            if group == ("preprocess",) and self._stage("preprocess").status == "failed":
                return self._finish_unreadable()
        self._finish()

    def _run_stage(self, key: str) -> None:
        with self.sessions() as s:
            queue.lock_owned(s, self.job_id, self.attempt)
            stage = s.get(ReviewStage, (self.review_id, key))
            stage.status, stage.attempts, stage.error = "running", stage.attempts + 1, None
            stage.started_at, stage.finished_at, stage.source = func.now(), None, "live"
            s.commit()
            attempts = stage.attempts
        last_try = attempts >= self.settings.max_attempts
        started = time.monotonic()
        values: dict
        try:
            output, status, detail = getattr(self, f"_do_{key}")(last_try)
            values = {"output": output, "status": status, "detail": detail, "partial": None}
        except queue.LostLease:
            raise
        except Exception as error:
            retry = getattr(error, "retryable", True) and not last_try and not isinstance(error, ValueError)
            self.log.warning("stage_failed", stage=key, attempt=attempts, retry=retry, exc_info=True)
            values = {
                "status": "waiting" if retry else "failed",
                "error": _reason(error),
                "detail": None,
                "output": None,
            }
        with self.sessions() as s:
            queue.lock_owned(s, self.job_id, self.attempt)
            stage = s.get(ReviewStage, (self.review_id, key))
            for name, value in values.items():
                setattr(stage, name, value)
            stage.seconds, stage.finished_at = round(time.monotonic() - started, 1), func.now()
            s.commit()
        self.log.info("stage", stage=key, status=values["status"], seconds=round(time.monotonic() - started, 1))
        if values["status"] == "waiting":
            raise Postponed(key)

    # ---- 단계 -------------------------------------------------------------

    def _do_preprocess(self, last_try: bool):
        folder = self.root / str(self.review_id)
        source = next(folder.glob("source.*"))
        doc = prepare(source, self.root, str(self.review_id), self.settings.max_pdf_pages)
        return doc, "done", f"{len(doc['pages'])}쪽"

    def _do_ocr(self, last_try: bool):
        if not self.settings.ocr_enabled:
            return {"texts": []}, "skipped", "글자 읽기를 꺼 두었어요"
        if find_spec("paddleocr") is None:
            raise ValueError("글자 읽기(PaddleOCR)가 설치되지 않은 서버예요")
        doc = run_document_ocr(self._document())
        texts = ocr_texts_from(doc)
        return {"texts": texts}, "done", f"{len(texts)}줄"

    def _do_detect(self, last_try: bool):
        """한 쪽이 끝날 때마다 저장한다. 다시 할 때는 못 끝낸 쪽부터 한다."""
        pages = self._detect_pages()
        done = (self._stage("detect").partial or {}).get("pages", [])
        for page in pages[len(done) :]:
            scene, candidates, trace = detect_page(page, progress=self._detect_progress(page.page, len(pages)))
            done = [
                *done,
                {
                    "scene": scene.model_dump(mode="json"),
                    "candidates": [c.model_dump(mode="json") for c in candidates],
                    "trace": trace,
                },
            ]
            self._update_stage("detect", partial={"pages": done})
        trace = [t for p in done for t in p["trace"]]
        # 확대 재확인만 실패한 것은 앞 묘사가 남아 있으므로 빈틈으로 보지 않는다
        gaps = [
            f"③ {'한국 맥락' if t['step'].startswith('korea') else '전체'} 점검 실패"
            for t in trace
            if t.get("error") and not t["step"].startswith("zoom")
        ]
        output = {**assemble(str(self.review_id), pages, done).model_dump(mode="json"), "trace": trace, "gaps": gaps}
        detail = f"요소 {len(output['candidates'])}개"
        return output, "degraded" if gaps else "done", detail + (" (일부 점검 실패)" if gaps else "")

    def _do_retrieve(self, last_try: bool):
        review = self._review()
        detect = self._stage("detect").output or {}
        ocr = (self._stage("ocr").output or {}).get("texts", [])
        payload = {
            "text": review.copy_text,
            "ocr_texts": dedupe_texts([*ocr, *detect.get("ocr_texts", [])]),
            "candidates": detect.get("candidates", []),
            "post_date": review.post_date,
            "target_country": review.target_country,
        }
        with self.sessions() as s:
            try:
                embedder = get_embedder(self.settings.embedder)
                store.embed_missing(s, embedder)
                out = retrieve(s, payload, embedder, allow_partial=last_try)
            except Exception:
                if not last_try:
                    raise
                # 임베딩 모델을 못 불러와도 표현 사전과 기념일은 찾는다
                self.log.exception("vector_search_unavailable")
                s.rollback()
                out = retrieve(s, payload, None)
                out["warnings"].append("사례 검색을 하지 못함. 표현 사전과 기념일만 확인함")
        detail = f"근거 {len(out['evidence'])}건"
        return out, "degraded" if out["warnings"] else "done", detail

    def _do_judge(self, last_try: bool):
        review = self._review()
        detect, evidence = self._stage("detect").output, self._stage("retrieve").output
        if detect is None:
            reason = "⑤ 탐지 결과가 없어 판결 모델을 부르지 않음"
            verdict = fallback_verdict(JudgeMeta(upload_id=str(review.id)), "none", "none", reason)
            return verdict.model_dump(mode="json"), "skipped", "탐지 결과가 없어 판결하지 않았어요"
        ocr = (self._stage("ocr").output or {}).get("texts", [])
        detect = {**detect, "ocr_texts": dedupe_texts([*ocr, *detect.get("ocr_texts", [])])}
        meta = JudgeMeta(
            upload_id=str(review.id),
            text=review.copy_text or None,
            post_date=review.post_date.isoformat() if review.post_date else None,
            channel=review.channel,
            target_country=review.target_country,
            image_paths=[p["model_image"] for p in self._document()["pages"]],
        )
        verdict = judge(meta, detect, evidence, strict=True).model_dump(mode="json")
        return verdict, "done", verdict["overall"]

    # ---- 마무리 -----------------------------------------------------------

    def _finish(self) -> None:
        with self.sessions() as s:
            job = queue.lock_owned(s, self.job_id, self.attempt)
            review = s.get(Review, self.review_id, with_for_update=True)
            finalize(s, review)
            job.status, job.lease_until = "done", None
            s.commit()
        self.log.info("analyzed", overall=review.verdict["overall"])

    def _finish_unreadable(self) -> None:
        with self.sessions() as s:
            job = queue.lock_owned(s, self.job_id, self.attempt)
            review = s.get(Review, self.review_id, with_for_update=True)
            error = s.get(ReviewStage, (self.review_id, "preprocess")).error
            review.status = "failed"
            s.add(ApprovalEvent(review_id=review.id, action="analysis_failed", actor=SYSTEM, comment=error or ""))
            job.status, job.lease_until = "failed", None
            s.commit()

    # ---- 도우미 -----------------------------------------------------------

    def _review(self) -> Review:
        with self.sessions() as s:
            return s.get(Review, self.review_id)

    def _stage(self, key: str) -> ReviewStage:
        with self.sessions() as s:
            return s.get(ReviewStage, (self.review_id, key))

    def _update_stage(self, key: str, **values) -> None:
        with self.lock, self.sessions() as s:
            queue.lock_owned(s, self.job_id, self.attempt)
            stage = s.get(ReviewStage, (self.review_id, key))
            for name, value in values.items():
                setattr(stage, name, value)
            s.commit()

    def _document(self) -> dict:
        return absolute_document(self._stage("preprocess").output, self.root)

    def _detect_pages(self) -> list[DetectPage]:
        return [
            DetectPage(original_path=p["original_image"], resized_path=p["model_image"], page=p["page_number"] - 1)
            for p in self._document()["pages"]
        ]

    def _detect_progress(self, page: int, total: int) -> Callable[..., None]:
        """화면에 보여 줄 한 줄. 두 점검과 확대 재확인이 동시에 돌아서 진행 중인 것을 모아 적는다."""
        labels = {"general": "전체 점검", "korea": "한국 맥락 점검", "zoom": "확대해서 다시 보기"}
        running: dict[str, None] = {}
        lock = threading.Lock()

        def progress(step: str, status: str, **_) -> None:
            with lock:
                if status == "running":
                    running[step] = None
                else:
                    running.pop(step, None)
                what = ", ".join(labels[k] for k in running) or "후보 정리"
            self._update_stage("detect", detail=(f"{page + 1}/{total}쪽 " if total > 1 else "") + f"{what} 중")

        return progress


def prepare(source: Path, root: Path, review_id: str, max_pages: int) -> dict:
    """② 전처리. API와 워커가 저장소를 다른 경로에 붙여도 되게 그림 경로는 상대 경로로 남긴다."""
    try:
        doc = preprocess(source, root, document_id=review_id, max_pages=max_pages)
    except (OSError, RuntimeError) as error:  # 깨진 그림이나 암호가 걸린 PDF
        raise ValueError("파일을 열지 못했어요. 깨졌거나 암호가 걸려 있는지 확인해 주세요.") from error
    for page in doc["pages"]:
        for name in ("original_image", "model_image"):
            page[name] = str(Path(page[name]).relative_to(root))
    return doc


def absolute_document(doc: dict, root: Path) -> dict:
    return {
        **doc,
        "pages": [
            {**p, "original_image": str(root / p["original_image"]), "model_image": str(root / p["model_image"])}
            for p in doc["pages"]
        ],
    }


def finalize(session: Session, review: Review) -> None:
    """단계 결과로 판결을 확정하고 결재 대기로 올린다. 커밋은 호출한 쪽이 한다."""
    stages = {x.key: x for x in session.scalars(select(ReviewStage).where(ReviewStage.review_id == review.id))}
    verdict = stages["judge"].output
    if verdict is None:
        meta = JudgeMeta(upload_id=str(review.id))
        reason = f"⑤ 판결 실패: {stages['judge'].error or '이유를 알 수 없음'}"
        verdict = fallback_verdict(meta, "none", "none", reason).model_dump(mode="json")
    review.verdict = _guard(dict(verdict), _gaps(stages))
    review.status = "pending"
    review.analysis_no += 1
    session.add(
        ApprovalEvent(
            review_id=review.id,
            action="analyzed",
            actor=SYSTEM,
            comment=f"{review.verdict['overall']}, 지적 {len(review.verdict['findings'])}건",
            snapshot=review.verdict,
        )
    )


def _gaps(stages: dict[str, ReviewStage]) -> list[str]:
    """이번 분석에서 보지 못한 부분"""
    gaps = []
    if stages["detect"].status == "failed":
        gaps.append(f"③ 탐지 실패: {stages['detect'].error}")
    gaps += (stages["detect"].output or {}).get("gaps", [])
    if stages["retrieve"].status == "failed":
        gaps.append(f"④ 맥락 검색 실패: {stages['retrieve'].error}")
    gaps += [f"④ {w}" for w in (stages["retrieve"].output or {}).get("warnings", [])]
    # 글자는 탐지 모델도 읽는다. 둘 다 못 읽었을 때만 빈틈이다.
    if stages["ocr"].status == "failed" and not (stages["detect"].output or {}).get("ocr_texts"):
        gaps.append(f"② 글자 읽기 실패: {stages['ocr'].error}")
    return gaps


def _guard(verdict: dict, gaps: list[str]) -> dict:
    """보지 못한 부분이 있는데 '특이 위험 미발견'이면 '추가 검토 필요'로 바꾼다."""
    verdict["notes"] = [*verdict.get("notes", []), *gaps]
    if gaps and verdict["overall"] == NO_RISK:
        verdict["overall"] = NEEDS_REVIEW
        verdict["approver_summary"] = "일부 단계가 실패해 확인하지 못한 부분이 있어요. 게시 전에 직접 확인해 주세요."
    return verdict


def _reason(error: Exception) -> str:
    """결재자에게 보여 줄 이유. 내부 오류의 전문은 로그에만 남긴다."""
    if isinstance(error, (ValueError, FileNotFoundError)) or hasattr(error, "retryable"):
        return str(error)[:300]
    return f"내부 오류({type(error).__name__})"
