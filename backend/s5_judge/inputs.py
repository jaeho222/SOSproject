"""⑤가 받는 입력(③ 탐지 후보, ④ 검색 근거)을 읽어 들이는 곳.

단계 간 형식(shared/schemas/candidates.py, evidence.py)은 ③·④ 담당이 정한다.
그 형식이 확정되기 전까지 ⑤는 여기서 받은 dict를 자기 내부 형식으로 바꿔 쓴다.
형식이 확정되면 이 파일의 변환 부분만 고치면 된다.

③ 탐지 (feat/detect, PR #2 리뷰 기준)
    {"request_id": ..., "candidates": [{"id", "description", "sources": [...], "bbox", "page", ...}]}
    bbox: [위, 왼, 아래, 오른], 0~1000 정수 좌표
④ 검색 (feat/rag Retriever.retrieve_json())
    {"evidence": [{"id", "kind", "category", "text", "source", "score", "matched_from", ...}],
     "category_vote": {...}}

bbox는 변환하지 않고 ③ 형식 그대로 결재 단계까지 넘긴다. (좌표 변환에서 생기는 어긋남을 막기 위함)
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# ③ 탐지 후보
# ---------------------------------------------------------------------------

class JudgeCandidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    description: str = ""
    sources: list[str] = Field(default_factory=list, description="carbon / carbon_zoom / exaone / ocr / text ...")
    page: int = 0
    text: Optional[str] = None
    bbox: Optional[list[float]] = Field(default=None, description="③ 형식 그대로: [위, 왼, 아래, 오른], 0~1000")
    confidence: Optional[float] = None
    crop_path: Optional[str] = None


class JudgeCandidates(BaseModel):
    request_id: str = ""
    candidates: list[JudgeCandidate] = Field(default_factory=list)
    ocr_texts: list[str] = Field(default_factory=list)


def parse_candidates(raw: Any) -> JudgeCandidates:
    """③ 출력(dict) 또는 이미 만든 JudgeCandidates를 받는다.

    필드 이름이 ③·④에서 조금씩 달라서(description/desc, sources/source, candidates/items) 둘 다 받는다.
    """
    if isinstance(raw, JudgeCandidates):
        return raw
    if raw is None:
        return JudgeCandidates()
    if hasattr(raw, "model_dump"):
        raw = raw.model_dump()
    items = raw.get("candidates", raw.get("items", [])) or []
    out = []
    for c in items:
        c = dict(c)
        if "description" not in c and "desc" in c:
            c["description"] = c.pop("desc")
        if "sources" not in c and "source" in c:
            src = c.pop("source")
            c["sources"] = src if isinstance(src, list) else [src]
        out.append(JudgeCandidate(**c))
    ocr = raw.get("ocr_texts") or ([raw["ocr_text"]] if raw.get("ocr_text") else [])
    return JudgeCandidates(
        request_id=str(raw.get("request_id") or raw.get("upload_id") or ""),
        candidates=out,
        ocr_texts=list(ocr),
    )


# ---------------------------------------------------------------------------
# ④ 검색 근거
# ---------------------------------------------------------------------------

EvidenceKind = Literal["lexicon", "case", "example", "calendar"]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="allow")  # 검색 쪽에서 필드를 더 붙여도 깨지지 않게

    id: str
    kind: str  # lexicon / case / example / calendar (새 종류가 생겨도 받는다)
    category: list[str] = Field(default_factory=list)
    text: str = ""
    source: str = ""
    score: float = 0.0
    matched_from: list[str] = Field(default_factory=list, description="'copy', 'ocr_0', 후보 id, 'date'")
    title: Optional[str] = None
    element: Optional[str] = None
    result: Optional[str] = None
    date: Optional[str] = None
    matched: Optional[str] = None
    ambiguous: Optional[bool] = None

    def display_title(self) -> str:
        if self.title:
            return self.title
        if self.kind == "lexicon" and self.id.startswith("lex:"):
            return self.id[4:]
        return self.text[:40]


class JudgeEvidence(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)
    category_vote: dict[str, float] = Field(default_factory=dict)


def parse_evidence(raw: Any) -> JudgeEvidence:
    """④ retrieve_json() 출력(dict) 또는 이미 만든 JudgeEvidence를 받는다."""
    if isinstance(raw, JudgeEvidence):
        return raw
    if raw is None:
        return JudgeEvidence()
    if hasattr(raw, "model_dump"):
        raw = raw.model_dump()
    return JudgeEvidence(**raw)
