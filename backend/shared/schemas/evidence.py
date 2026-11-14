"""Evidence — ④ 맥락 검색 → ⑤ 판결·검증

[초안 · 장건희 제안 / 확정은 ④ 담당(전재호)]
feat/rag 브랜치의 Retriever.retrieve_json() 출력 형식을 그대로 받도록 맞췄다.
    Evidence(**retriever.retrieve_json(payload))

판결은 여기 있는 id만 근거로 인용할 수 있다. ⑤ verify.py가 이 id 목록으로 판결을 검사한다.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

EvidenceKind = Literal["lexicon", "case", "example", "calendar"]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="allow")  # 검색 쪽에서 필드를 더 붙여도 깨지지 않게

    id: str = Field(description="검색 결과 안에서 유일. 예: 'lex:홍어', 사례 id, 예시 문장 id")
    kind: EvidenceKind
    category: list[str] = Field(default_factory=list, description="지역/성별/정치 ... 카테고리 체계")
    text: str = Field(default="", description="표현 의미 / 사례 설명 / 예시 문장")
    source: str = Field(default="", description="출처 URL 또는 데이터셋 이름")
    score: float = 0.0
    matched_from: list[str] = Field(
        default_factory=list,
        description="어느 입력에서 걸렸는지: 'copy', 'ocr_0', 후보 id, 'date'(게시일 주변 기념일 사례)",
    )
    # 종류별 추가 필드 (있을 때만)
    title: Optional[str] = Field(default=None, description="사례명")
    element: Optional[str] = Field(default=None, description="사례의 문제요소")
    result: Optional[str] = Field(default=None, description="사례 결과 (사과, 불매 ...)")
    date: Optional[str] = Field(default=None, description="사례 날짜 또는 기념일")
    matched: Optional[str] = Field(default=None, description="표현 사전: 실제로 매칭된 글자")
    ambiguous: Optional[bool] = Field(default=None, description="표현 사전: 일반어로도 쓰이면 True")

    def display_title(self) -> str:
        if self.title:
            return self.title
        if self.kind == "lexicon" and self.id.startswith("lex:"):
            return self.id[4:]
        return self.text[:40]


class Evidence(BaseModel):
    evidence: list[EvidenceItem] = Field(default_factory=list)
    category_vote: dict[str, float] = Field(default_factory=dict)
