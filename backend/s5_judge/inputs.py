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

형식 검사: 외부 응답을 읽는 경계라서 필수 키와 타입을 확인한다.
검색 실패·잘못된 응답을 '근거 0건'으로 읽으면 판결이 '특이 위험 미발견'으로 끝날 수 있기 때문.
형식이 틀리면 InputFormatError를 던지고, judge()가 '추가 검토 필요'로 바꿔 돌려준다.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class InputFormatError(ValueError):
    """③·④에서 받은 응답이 약속한 형식이 아님 (검색 실패, 다른 API 응답, 필수 키 누락 등)."""


def _as_dict(raw: Any, what: str) -> dict:
    if hasattr(raw, "model_dump"):
        raw = raw.model_dump()
    if not isinstance(raw, dict):
        raise InputFormatError(f"{what} 응답이 객체(dict)가 아님: {type(raw).__name__}")
    if "error" in raw:
        raise InputFormatError(f"{what} 응답에 오류가 있음: {raw['error']}")
    return raw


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
    None은 '탐지 단계를 거치지 않음'(문구만 있는 자료)으로 보고 후보 0개로 받는다.
    dict인데 후보 목록 키가 없거나 배열이 아니면 InputFormatError.
    """
    if isinstance(raw, JudgeCandidates):
        return raw
    if raw is None:
        return JudgeCandidates()
    raw = _as_dict(raw, "③ 탐지")
    key = "candidates" if "candidates" in raw else "items" if "items" in raw else None
    if key is None:
        raise InputFormatError(f"③ 탐지 응답에 'candidates' 키가 없음 (받은 키: {sorted(raw)})")
    items = raw[key]
    if not isinstance(items, list):
        raise InputFormatError(f"③ 탐지 응답의 '{key}'가 배열이 아님: {type(items).__name__}")
    out = []
    for c in items:
        if not isinstance(c, dict):
            raise InputFormatError(f"③ 탐지 후보가 객체(dict)가 아님: {type(c).__name__}")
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
    """④ retrieve_json() 출력(dict) 또는 이미 만든 JudgeEvidence를 받는다.

    정상적인 빈 결과 {"evidence": [], ...}만 '근거 0건'으로 받는다.
    None, 오류 응답, 'evidence' 키가 없는 응답(예: /retrieve의 lexicon_hits 형식)은 InputFormatError.
    """
    if isinstance(raw, JudgeEvidence):
        return raw
    if raw is None:
        raise InputFormatError("④ 검색 응답이 없음 (None)")
    raw = _as_dict(raw, "④ 검색")
    if "evidence" not in raw:
        raise InputFormatError(
            f"④ 검색 응답에 'evidence' 키가 없음 (받은 키: {sorted(raw)}). /evidence(retrieve_json) 응답인지 확인"
        )
    if not isinstance(raw["evidence"], list):
        raise InputFormatError(f"④ 검색 응답의 'evidence'가 배열이 아님: {type(raw['evidence']).__name__}")
    try:
        return JudgeEvidence(**raw)
    except Exception as e:  # 항목 안의 필수 필드(id, kind) 누락 등
        raise InputFormatError(f"④ 검색 근거 항목 형식 오류: {e}") from e
