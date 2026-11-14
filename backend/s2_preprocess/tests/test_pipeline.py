
import json
from pathlib import Path

import pymupdf as fitz
import pytest
from PIL import Image, ImageDraw, ImageFont

from s2_preprocess import preprocess, run_document_ocr
from shared.schemas.preprocessed import PreprocessedDocument


def test_preprocess_pipeline(tmp_path):
    input_pdf = tmp_path / "sample.pdf"

    # 2페이지짜리 PDF 생성
    with fitz.open() as pdf:
        pdf.new_page(width=300, height=400)
        pdf.new_page(width=300, height=400)
        pdf.save(input_pdf)

    result = preprocess(
        input_pdf,
        output_root=tmp_path / "storage",
    )

    assert result["document_id"].startswith("doc_")
    assert len(result["pages"]) == 2

    for page in result["pages"]:
        assert page["ocr"] is None
        assert page["original_size"][0] > 0
        assert page["model_size"][0] <= 1536
        assert page["model_size"][1] <= 1536

    output_dir = tmp_path / "storage" / result["document_id"]
    json_path = output_dir / "preprocessed.json"

    assert json_path.exists()

    with open(json_path, encoding="utf-8") as file:
        saved = json.load(file)

    assert saved["document_id"] == result["document_id"]
    assert len(saved["pages"]) == 2


def get_korean_font(size=60):
    font_paths = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "C:/Windows/Fonts/malgun.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ]

    for path in font_paths:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue

    pytest.skip("사용 가능한 한국어 폰트가 없어 OCR 통합 테스트를 건너뜁니다.")


def test_full_pipeline_with_ocr(tmp_path):
    pytest.importorskip("paddleocr")

    # 1. 한국어 테스트 이미지 생성
    image_path = tmp_path / "poster.png"

    image = Image.new("RGB", (1000, 300), "white")
    draw = ImageDraw.Draw(image)
    font = get_korean_font()

    draw.text(
        (100, 100),
        "한국 전통문화 축제",
        font=font,
        fill="black",
    )
    image.save(image_path)

    # 2. 이미지 변환 및 리사이즈
    result = preprocess(
        image_path,
        output_root=tmp_path / "storage",
    )

    # 3. OCR 실행
    result = run_document_ocr(result)

    # 4. OCR 결과 검증
    assert len(result["pages"]) == 1

    page = result["pages"][0]

    assert page["ocr"] is not None
    assert len(page["ocr"]["blocks"]) > 0
    assert "한국" in page["ocr"]["full_text"]

    # 5. JSON 저장 확인
    output_dir = tmp_path / "storage" / result["document_id"]
    json_path = output_dir / "ocr_result.json"

    assert json_path.exists()

    with open(json_path, encoding="utf-8") as file:
        saved = json.load(file)

    assert saved["pages"][0]["ocr"] is not None

    # 6. 공통 스키마 검증
    document = PreprocessedDocument.model_validate(result)

    assert document.pages[0].ocr is not None
    assert len(document.pages[0].ocr.blocks) > 0
