"""Candidates — ③ 탐지 → ④ 맥락 검색 (정의: 이주호)

탐지 단계는 '위험하다'는 판단을 하지 않는다. 보이는 것을 중립적으로 묘사하고 위치만 찍는다.
예: "욱일기" (X) → "붉은 원에서 방사형 줄이 퍼지는 깃발" (O)
"""
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field

# 위치: [위, 왼, 아래, 오른], 이미지 크기 대비 0~1000 비율 (Gemini box_2d 형식과 같음)
BBox = Annotated[list[int], Field(min_length=4, max_length=4)]


class Category(str, Enum):
    symbol = "symbol"                  # 상징·표식 (깃발, 계급장, 문장, 문양)
    text = "text"                      # 문구
    person_gesture = "person_gesture"  # 인물·복장·제스처
    color_combo = "color_combo"        # 색·조합
    date_number = "date_number"        # 날짜·숫자
    object = "object"                  # 사물·음식·동물·건물
    other = "other"


class Source(str, Enum):
    carbon = "carbon"              # Gemini 4 Carbon 전체 점검
    carbon_korea = "carbon_korea"  # EXAONE 대신 Carbon 이 한국 특화 프롬프트로 점검
    exaone = "exaone"              # EXAONE 한국 특화 점검
    zoom = "zoom"                  # 원본 확대 재확인


class TextItem(BaseModel):
    text: str
    bbox: BBox | None = None


class Candidate(BaseModel):
    id: str                            # "p0-c1" (쪽-번호)
    page: int = 0
    category: Category
    description: str                   # 중립 묘사
    text: str | None = None            # 글자 요소면 읽은 글자
    bbox: BBox | None = None
    small_detail: bool = False         # 작아서 확대해 봐야 하는 요소
    certain: bool = False              # 모델이 모양을 분명히 봤다고 했나
    search_hints: list[str] = []       # ④ 검색용 힌트 (결론 아님 — 판결에서 근거로 쓰지 말 것)
    sources: list[Source]              # 어느 경로가 찾았는지
    zoom_note: str | None = None       # 확대 재확인 결과


class PageScene(BaseModel):
    page: int = 0
    scene: str                         # 이미지 전체 한 줄 묘사
    texts: list[TextItem] = []         # 모델이 읽은 글자 전부 (OCR 과 대조용)


class Candidates(BaseModel):
    request_id: str
    pages: list[PageScene]
    candidates: list[Candidate]
    ocr_texts: list[str] = []          # ② OCR 줄 (있으면). ④ 검색·⑤ 판결이 같이 읽는다
