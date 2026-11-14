"""Candidates — ③ 탐지 → ④ 맥락 검색

[초안 · 장건희 제안 / 확정은 ③ 담당(이주호)]
④ 검색(feat/rag)은 후보의 id·desc·source를 쓰고, ⑤ 판결은 bbox·crop_path까지 쓴다.

좌표 규칙: bbox는 페이지 크기 기준 0~1 정규화 [x1, y1, x2, y2] (왼쪽 위가 0,0).
축소본·원본 해상도가 달라도 같은 값을 쓸 수 있게 하기 위함.
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

CandidateSource = Literal["carbon", "carbon_zoom", "exaone", "ocr", "text"]


class Candidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(description="후보 ID. 예: 'c1'. 검색·판결에서 이 ID로 가리킨다")
    source: CandidateSource = Field(description="어느 경로에서 나왔는지")
    desc: str = Field(description="보이는 것을 중립적으로 묘사. 예: '붉은 원에서 방사형 줄이 퍼지는 깃발'")
    page: int = Field(default=0, description="여러 장 자료일 때 페이지 번호 (0부터)")
    text: Optional[str] = Field(default=None, description="요소 안에서 읽은 글자가 있으면")
    bbox: Optional[list[float]] = Field(default=None, description="[x1, y1, x2, y2], 0~1 정규화")
    confidence: float = Field(default=0.5, ge=0, le=1)
    crop_path: Optional[str] = Field(default=None, description="확대 재확인에 쓴 잘라 낸 이미지 경로")


class Candidates(BaseModel):
    upload_id: str = ""
    items: list[Candidate] = Field(default_factory=list)
    ocr_texts: list[str] = Field(default_factory=list, description="이미지 OCR 결과 (④ 검색의 ocr_texts와 같음)")
