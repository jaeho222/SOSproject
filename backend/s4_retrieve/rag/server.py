"""팀원들이 HTTP로 붙을 수 있는 검색 API.

  pip install fastapi uvicorn
  (backend 폴더에서) uvicorn s4_retrieve.rag.server:app --port 8000
  → POST http://localhost:8000/retrieve
"""
import os

from fastapi import FastAPI
from pydantic import BaseModel

from .retriever import Retriever, to_prompt_context

app = FastAPI(title="Marketing Risk RAG")
from ..retrieve import index_dir

_retriever = Retriever(str(index_dir()))


class Query(BaseModel):
    copy_text: str = ""
    ocr_texts: list[str] = []
    image_description: str = ""
    suspicions: list[str] = []
    k_cases: int = 5
    k_examples: int = 10


@app.post("/retrieve")
def retrieve(q: Query):
    r = _retriever.retrieve(q.copy_text, q.ocr_texts, q.image_description, q.suspicions,
                            q.k_cases, q.k_examples)
    return {**r, "prompt_context": to_prompt_context(r)}


@app.post("/evidence")
def evidence(payload: dict):
    """파이프라인 형식 (ocr_texts / candidates / date / country) → evidence JSON"""
    from ..retrieve import retrieve as _pipeline_retrieve
    return _pipeline_retrieve(payload)


@app.get("/lexicon/match")
def lexicon_match(text: str):
    return _retriever.lexicon.match(text)


@app.get("/health")
def health():
    return {"ok": True, **_retriever.meta}
