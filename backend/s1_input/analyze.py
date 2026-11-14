"""① 업로드 → ②~⑤ 끝까지 검사하는 API.

POST /analyze (multipart)
  file           PDF 또는 이미지 (필수)
  text           마케팅 문구 (선택)
  post_date      게시일 YYYY-MM-DD (선택)
  channel        채널 (선택)
  target_country 대상 국가 (선택, 기본 KR)

응답: {document_id, verdict, candidates, evidence, timings, warnings}
  - verdict 가 결재 화면에 보여 줄 판결 (Verdict 스키마)
  - candidates[].bbox 는 0~1000 비율 좌표 [y0, x0, y1, x1] — 프론트 미리보기 위에 그대로 그릴 수 있다
  - 한 장에 1~2분 걸린다 (③ 탐지·⑤ 판결이 모델 호출)
"""
from __future__ import annotations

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
    return res
