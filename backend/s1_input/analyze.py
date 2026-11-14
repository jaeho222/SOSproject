"""① 업로드 → ②~⑤ 끝까지 검사하는 API.

POST /analyze (multipart)
  file           PDF 또는 이미지 (필수)
  text           마케팅 문구 (선택)
  post_date      게시일 YYYY-MM-DD (선택)
  channel        채널 (선택)
  target_country 대상 국가 (선택, 기본 KR)

응답: {document_id, verdict, candidates, evidence, timings, warnings, approval_id}
  - approval_id: ⑥ 결재 대기 목록에 올라간 id (프론트 /approval?id=…). SUPABASE_SECRET_KEY 가 없으면 null
  - verdict 가 결재 화면에 보여 줄 판결 (Verdict 스키마)
  - candidates[].bbox 는 0~1000 비율 좌표 [y0, x0, y1, x1] — 프론트 미리보기 위에 그대로 그릴 수 있다
  - 한 장에 1~2분 걸린다 (③ 탐지·⑤ 판결이 모델 호출)
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.s1_input.api import upload_document

router = APIRouter(tags=["analyze"])


@router.post("/analyze")
async def analyze(file: UploadFile = File(...), text: Optional[str] = Form(None),
                  post_date: Optional[str] = Form(None), channel: Optional[str] = Form(None),
                  target_country: str = Form("KR")) -> dict:
    doc = await upload_document(file)          # 저장 + ② 전처리 (형식·크기 검사 포함)
    from backend import pipeline              # OCR·모델 모듈은 이 API 를 처음 부를 때 불러온다
    res = await run_in_threadpool(pipeline.run, preprocessed=doc, text=text or None,
                                  post_date=post_date or None, channel=channel or None,
                                  target_country=target_country or "KR")
    res.pop("preprocessed", None)
    res.pop("trace", None)
    res["approval_id"] = await run_in_threadpool(_register_approval, res)
    return res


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
