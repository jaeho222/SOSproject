"""Preprocessed — ② 전처리 → ③ 탐지"""

from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class OCRBlock(BaseModel):
    """OCR이 인식한 개별 텍스트 영역"""

    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: tuple[int, int, int, int]


class OCRResult(BaseModel):
    """페이지 한 장의 OCR 결과"""

    image_path: str
    full_text: str
    blocks: list[OCRBlock]


class PreprocessedPage(BaseModel):
    """전처리된 페이지 정보"""

    page_number: int = Field(ge=1)

    original_image: str
    model_image: str

    original_size: tuple[int, int]
    model_size: tuple[int, int]

    # OCR은 이미지 변환 이후 별도로 실행되므로
    # 완료 전에는 None일 수 있음
    ocr: Optional[OCRResult] = None


class PreprocessedDocument(BaseModel):
    """전처리 단계의 최종 출력"""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    pages: list[PreprocessedPage] = Field(min_length=1)
