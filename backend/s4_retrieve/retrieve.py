"""④ 맥락 검색 — 전재호

입력/출력 모두 JSON(dict). 파이프라인에서는 이 함수 하나만 부른다.

    from s4_retrieve.retrieve import retrieve          # backend 폴더에서 실행할 때
    out = retrieve({
        "text": "마케팅 문구",                              # (선택) = copy_text
        "ocr_texts": ["이미지 속 글자", ...],
        "candidates": [...],                               # ③ 탐지 출력의 candidates 그대로
        "post_date": "2026-05-17",                         # (선택) = date
        "target_country": "KR",                            # (선택) = country
    })
    # → {"evidence": [...], "category_vote": {...}}       ⑤ judge() 에 그대로 넘긴다

인덱스 위치는 .env 의 RAG_INDEX (기본 storage/rag_index). 상대 경로는 저장소 루트 기준.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .rag.retriever import Retriever, _date_hit, _parse_date

REPO_ROOT = Path(__file__).resolve().parents[2]
CALENDAR = Path(__file__).resolve().parent / "context_db" / "calendar.json"

log = logging.getLogger(__name__)
_retriever: Retriever | None = None
_load_error: str | None = None
_calendar: list[dict] | None = None


def repo_path(p: str | os.PathLike) -> Path:
    p = Path(p)
    return p if p.is_absolute() else REPO_ROOT / p


def index_dir() -> Path:
    return repo_path(os.environ.get("RAG_INDEX") or "storage/rag_index")


def _load_retriever() -> Retriever | None:
    """인덱스와 임베딩 모델은 처음 부를 때 한 번만 로드한다. 실패하면 이유를 기억해 두고 None."""
    global _retriever, _load_error
    if _retriever is None and _load_error is None:
        try:
            _retriever = Retriever(str(index_dir()))
        except Exception as e:   # 인덱스 없음, 모델 로드 실패 등 — 파이프라인 전체를 멈추지 않는다
            _load_error = f"{type(e).__name__}: {e}"
            log.warning("④ 검색 인덱스를 불러오지 못해 사례·표현 검색 없이 진행합니다 — %s", _load_error)
    return _retriever


def retrieve(payload: dict) -> dict:
    """검색이 실패해도 예외를 던지지 않는다. 그때는 기념일만 담고 "warnings"에 이유를 적어 돌려준다."""
    warnings: list[str] = []
    out = {"evidence": [], "category_vote": {}}
    r = _load_retriever()
    if r is None:
        warnings.append(f"검색 인덱스 로드 실패: {_load_error}")
    else:
        try:
            out = r.retrieve_json(payload)
        except Exception as e:
            log.exception("④ 검색 중 오류")
            warnings.append(f"검색 중 오류: {type(e).__name__}: {e}")
    try:
        out["evidence"] += calendar_hits(payload)
    except Exception as e:
        log.exception("④ 기념일 조회 중 오류")
        warnings.append(f"기념일 조회 오류: {type(e).__name__}: {e}")
    if warnings:
        out["warnings"] = warnings   # ⑤ 는 모르는 키를 무시한다
    return out


def ocr_texts_from(preprocessed: dict) -> list[str]:
    """② 전처리+OCR 결과(run_document_ocr 출력)에서 OCR 글자 줄을 뽑는다. 줄마다 따로 검색된다."""
    out = []
    for page in preprocessed.get("pages") or []:
        ocr = page.get("ocr") or {}
        lines = [b.get("text", "") for b in ocr.get("blocks") or []] or (ocr.get("full_text") or "").splitlines()
        out += [t.strip() for t in lines if t and t.strip()]
    return list(dict.fromkeys(out))   # 중복 줄 제거, 순서 유지


def calendar_hits(payload: dict) -> list[dict]:
    """게시일 ±date_window_days 안에 있는 기념일 (context_db/calendar.json)."""
    global _calendar
    post = _parse_date(payload.get("date") or payload.get("post_date"))
    if not post:
        return []
    if _calendar is None:
        _calendar = json.loads(CALENDAR.read_text(encoding="utf-8")) if CALENDAR.exists() else []
    window = int(payload.get("date_window_days", 3))
    country = str(payload.get("country") or payload.get("target_country") or "").upper()
    hits = []
    for c in _calendar:
        cs = [str(x).upper() for x in (c.get("국가") or [])]
        if country and cs and country not in cs:
            continue
        if _date_hit(c.get("날짜", ""), post, window):
            hits.append({"id": f"cal:{c.get('날짜')}", "kind": "calendar",
                         "category": c.get("카테고리") or [], "title": c.get("이름", ""),
                         "text": c.get("설명", ""), "date": c.get("날짜", ""), "source": c.get("출처", ""),
                         "score": 1.0, "matched_from": ["date"]})
    return hits
