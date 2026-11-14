"""팀원들이 HTTP로 붙을 수 있는 검색 API.

  pip install fastapi uvicorn
  (backend 폴더에서) uvicorn s4_retrieve.rag.server:app --port 8000
  → POST http://localhost:8000/retrieve
"""
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .retriever import Retriever, to_prompt_context

app = FastAPI(title="Marketing Risk RAG")
# 프론트엔드가 어느 주소에서 열리든 브라우저로 바로 부를 수 있게 모두 허용 (해커톤 데모용)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
from .. import retrieve as _pipeline

_legacy: Retriever | None = None


def _retriever() -> Retriever:
    """서버가 켜질 때가 아니라 처음 부를 때 로드한다 (인덱스가 없어도 /evidence, /health는 응답)."""
    global _legacy
    if _legacy is None:
        _legacy = _pipeline._load_retriever()
        if _legacy is None:
            raise HTTPException(503, f"검색 인덱스를 불러오지 못했습니다: {_pipeline._load_error}")
    return _legacy


class Query(BaseModel):
    copy_text: str = ""
    ocr_texts: list[str] = []
    image_description: str = ""
    suspicions: list[str] = []
    k_cases: int = 5
    k_examples: int = 10


@app.post("/retrieve")
def retrieve(q: Query):
    r = _retriever().retrieve(q.copy_text, q.ocr_texts, q.image_description, q.suspicions,
                            q.k_cases, q.k_examples)
    return {**r, "prompt_context": to_prompt_context(r)}


@app.post("/evidence")
def evidence(payload: dict):
    """파이프라인 형식 (ocr_texts / candidates / date / country) → evidence JSON"""
    return _pipeline.retrieve(payload)


@app.get("/lexicon/match")
def lexicon_match(text: str):
    return _retriever().lexicon.match(text)


@app.get("/health")
def health():
    r = _pipeline._load_retriever()
    return {"ok": r is not None, "error": _pipeline._load_error, **(r.meta if r else {})}
