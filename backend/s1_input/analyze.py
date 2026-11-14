"""① 업로드 → ②~⑤ 끝까지 검사하는 API.

POST /analyze (multipart)
  file           PDF 또는 이미지 (필수)
  text           마케팅 문구 (선택)
  post_date      게시일 YYYY-MM-DD (선택, 실제 없는 날짜면 422)
  channel        채널 (선택)
  target_country 대상 국가 (선택, 기본 KR)

응답: {document_id, verdict, candidates, evidence, timings, warnings, approval_id}
  - approval_id: ⑥ 결재 대기 목록에 올라간 id (프론트 /approval?id=…). SUPABASE_SECRET_KEY 가 없으면 null
  - verdict 가 결재 화면에 보여 줄 판결 (Verdict 스키마)
  - candidates.candidates[].bbox 는 0~1000 비율 좌표 [y0, x0, y1, x1] — 프론트 미리보기 위에 그대로 그릴 수 있다
  - 한 장에 2~5분 걸린다 (③ 탐지·⑤ 판결이 모델 호출)
  - ③ 경로 일부·④ 검색이 실패하면 '특이 위험 미발견' 대신 '추가 검토 필요' (이유는 verdict.notes · warnings)

진행 상황을 보여 줄 때 (화면용):
  POST /analyze/jobs     같은 입력. 파일 저장·② 전처리까지 하고 바로 202 + 작업 상태를 돌려준다
  GET  /analyze/jobs/{id} 작업 상태 {id, status, elapsed, stages[], result?, error?}
    - status: running | done | error
    - stages[]: {key, label, status(pending|running|done|warn|error|skipped), seconds, detail}
    - result: 끝나면 POST /analyze 응답과 같은 모양
  작업은 서버 메모리에만 있다 (재시작하면 사라짐, 최근 100개만 보관).

결재 화면에 검사한 이미지를 보여 줄 때:
  GET /api/uploads/{document_id}               {document_id, pages: [{page, width, height}]} (page 는 0부터, 판결 locations 와 같게)
  GET /api/uploads/{document_id}/pages/{page}  그 쪽의 모델 입력용 이미지 (PNG)
  bbox(0~1000 비율)는 이 이미지 크기에 그대로 맞춰 그리면 된다.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from backend.s1_input import api as _input_api
from backend.s1_input.api import upload_document

router = APIRouter(tags=["analyze"])
log = logging.getLogger("analyze")


def _run_all(doc: dict, opts: dict, progress=None) -> dict:
    """②~⑤ 실행 후 ⑥ 결재 등록까지. POST /analyze 와 작업 API 가 같이 쓴다."""
    from backend import pipeline              # OCR·모델 모듈은 이 API 를 처음 부를 때 불러온다
    res = pipeline.run(preprocessed=doc, progress=progress, **opts)
    res.pop("preprocessed", None)
    res.pop("trace", None)
    if progress:
        progress("approval", "running")
    t = time.time()
    res["approval_id"] = _register_approval(res)
    if progress:
        sec = round(time.time() - t, 1)
        if res["approval_id"]:
            progress("approval", "done", seconds=sec, detail="결재 대기 목록에 등록")
        elif not os.getenv("SUPABASE_SECRET_KEY"):
            progress("approval", "skipped", seconds=sec, detail="결재 키 없음 — 등록 안 함")
        else:
            progress("approval", "warn", seconds=sec, detail="등록 실패 — 판결만 확인")
    return res


def _opts(text, post_date, channel, target_country) -> dict:
    return {"text": text or None, "post_date": _valid_date(post_date), "channel": channel or None,
            "target_country": target_country or "KR"}


@router.post("/analyze")
async def analyze(file: UploadFile = File(...), text: Optional[str] = Form(None),
                  post_date: Optional[str] = Form(None), channel: Optional[str] = Form(None),
                  target_country: str = Form("KR")) -> dict:
    opts = _opts(text, post_date, channel, target_country)   # 파일을 처리하기 전에 날짜를 막는다
    doc = await upload_document(file)          # 저장 + ② 전처리 (형식·크기 검사 포함)
    return await run_in_threadpool(_run_all, doc, opts)


# ---------------------------------------------------------------- 진행 상황을 보여 주는 작업 API

STAGES = [
    ("preprocess", "업로드 · 전처리"),
    ("detect", "위험 요소 탐지"),
    ("retrieve", "역사·문화 맥락 검색"),
    ("judge", "판결"),
    ("approval", "결재 등록"),
]
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()
_MAX_JOBS = 100


def _new_job() -> dict:
    job = {"id": uuid.uuid4().hex, "status": "running", "started": time.time(), "finished": None,
           "stages": [{"key": k, "label": label, "status": "pending", "seconds": None, "detail": None}
                      for k, label in STAGES],
           "result": None, "error": None}
    with _JOBS_LOCK:
        _JOBS[job["id"]] = job
        if len(_JOBS) > _MAX_JOBS:                 # 오래된 끝난 작업부터 버린다
            for old in sorted((j for j in _JOBS.values() if j["status"] != "running"),
                              key=lambda j: j["started"])[: len(_JOBS) - _MAX_JOBS]:
                _JOBS.pop(old["id"], None)
    return job


def _set_stage(job: dict, key: str, status: str, seconds=None, detail=None) -> None:
    with _JOBS_LOCK:
        for st in job["stages"]:
            if st["key"] == key:
                st["status"] = status
                if seconds is not None:
                    st["seconds"] = seconds
                if detail is not None:
                    st["detail"] = detail


def _public(job: dict) -> dict:
    with _JOBS_LOCK:
        end = job["finished"] or time.time()
        return {"id": job["id"], "status": job["status"], "elapsed": round(end - job["started"], 1),
                "stages": [dict(st) for st in job["stages"]], "result": job["result"], "error": job["error"]}


def _run_job(job: dict, doc: dict, opts: dict) -> None:
    try:
        res = _run_all(doc, opts, progress=lambda key, status, **info: _set_stage(job, key, status, **info))
        with _JOBS_LOCK:
            job["result"], job["status"] = res, "done"
    except Exception as e:
        log.exception("분석 작업 실패")
        with _JOBS_LOCK:
            job["status"], job["error"] = "error", f"분석 중 오류가 발생했습니다: {type(e).__name__}"
            for st in job["stages"]:
                if st["status"] == "running":
                    st["status"] = "error"
    finally:
        with _JOBS_LOCK:
            job["finished"] = time.time()


@router.post("/analyze/jobs", status_code=202)
async def start_analysis(file: UploadFile = File(...), text: Optional[str] = Form(None),
                         post_date: Optional[str] = Form(None), channel: Optional[str] = Form(None),
                         target_country: str = Form("KR")) -> dict:
    opts = _opts(text, post_date, channel, target_country)
    t = time.time()
    doc = await upload_document(file)          # 형식·크기 오류는 작업을 만들기 전에 400/413 으로 돌려준다
    job = _new_job()
    job["started"] = t                         # 경과 시간은 업로드부터 센다
    _set_stage(job, "preprocess", "done", seconds=round(time.time() - t, 1), detail=f"{len(doc['pages'])}쪽")
    threading.Thread(target=_run_job, args=(job, doc, opts), daemon=True, name=f"analyze-{job['id'][:8]}").start()
    return _public(job)


@router.get("/analyze/jobs/{job_id}")
def analysis_status(job_id: str) -> dict:
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="분석 작업을 찾을 수 없습니다 (서버가 다시 시작됐을 수 있습니다).")
    return _public(job)


# ---------------------------------------------------------------- 검사한 이미지 (결재 화면용)

_DOC_ID = re.compile(r"^doc_[0-9a-f]{6,64}$")
_NO_UPLOAD = "검사한 이미지를 찾을 수 없습니다."


def _upload_pages(document_id: str) -> tuple:
    """저장소의 ② 전처리 결과에서 쪽 목록을 읽는다. 아이디 모양이 다르거나 없으면 404."""
    if not _DOC_ID.fullmatch(document_id):
        raise HTTPException(status_code=404, detail=_NO_UPLOAD)
    root = _input_api._storage_dir().resolve()   # ① 업로드와 같은 저장소
    meta = root / document_id / "preprocessed.json"
    if not meta.is_file():
        raise HTTPException(status_code=404, detail=_NO_UPLOAD)
    return root, json.loads(meta.read_text(encoding="utf-8")).get("pages", [])


@router.get("/api/uploads/{document_id}")
def upload_info(document_id: str) -> dict:
    _, pages = _upload_pages(document_id)
    out = []
    for p in sorted(pages, key=lambda x: x["page_number"]):
        w, h = p.get("model_size") or p.get("original_size") or (None, None)
        out.append({"page": p["page_number"] - 1, "width": w, "height": h})
    return {"document_id": document_id, "pages": out}


@router.get("/api/uploads/{document_id}/pages/{page}")
def upload_page(document_id: str, page: int) -> FileResponse:
    root, pages = _upload_pages(document_id)
    hit = next((p for p in pages if p["page_number"] - 1 == page), None)
    if hit is None:
        raise HTTPException(status_code=404, detail=_NO_UPLOAD)
    path = Path(hit.get("model_image") or hit["original_image"]).resolve()
    # 저장소 밖 파일은 내주지 않는다 (preprocessed.json 경로가 바뀌었거나 조작된 경우)
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail=_NO_UPLOAD)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


def _valid_date(v: Optional[str]) -> Optional[str]:
    """빈 값은 None, 실제 날짜면 YYYY-MM-DD, 아니면 422 (④ 가 조용히 기념일 검사를 건너뛰지 않게)."""
    if not v or not v.strip():
        return None
    try:
        return date.fromisoformat(v.strip()).isoformat()
    except ValueError:
        raise HTTPException(status_code=422, detail=f"게시일 형식이 올바르지 않습니다 (YYYY-MM-DD): {v}")


def _register_approval(res: dict) -> Optional[str]:
    """⑤ 판결을 ⑥ 결재 대기 목록에 올린다. 실패해도 판결 결과는 그대로 돌려준다."""
    if not os.getenv("SUPABASE_SECRET_KEY"):
        res["warnings"].append("⑥ 결재 등록 안 함: SUPABASE_SECRET_KEY 없음")
        return None
    try:
        from backend.s6_approval.db import create_approval
        from backend.shared.schemas.verdict import Verdict

        return create_approval(Verdict(**res["verdict"]))["id"]
    except Exception as e:
        res["warnings"].append(f"⑥ 결재 등록 실패: {type(e).__name__}: {e}")
        return None
