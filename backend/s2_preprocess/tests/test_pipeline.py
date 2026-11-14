
import json

import pymupdf as fitz

from backend.s2_preprocess import preprocess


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

    output_dir = (
        tmp_path / "storage" / result["document_id"]
    )

    json_path = output_dir / "preprocessed.json"
    assert json_path.exists()

    with open(json_path, encoding="utf-8") as file:
        saved = json.load(file)

    assert saved["document_id"] == result["document_id"]
    assert len(saved["pages"]) == 2


from PIL import Image, ImageDraw, ImageFont

from backend.s2_preprocess import run_document_ocr


def test_full_pipeline_with_ocr(tmp_path):
    # 1. 한국어 테스트 이미지 생성
    image_path = tmp_path / "poster.png"

    image = Image.new("RGB", (1000, 300), "white")
    draw = ImageDraw.Draw(image)

    font = ImageFont.truetype(
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        60,
    )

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
    output_dir = (
        tmp_path / "storage" / result["document_id"]
    )

    json_path = output_dir / "ocr_result.json"
    assert json_path.exists()

    with open(json_path, encoding="utf-8") as file:
        saved = json.load(file)

    assert saved["pages"][0]["ocr"] is not None

    # OCR 결과가 공통 스키마와 호환되는지 검증
    from backend.shared.schemas.preprocessed import PreprocessedDocument

    document = PreprocessedDocument.model_validate(result)

    assert document.pages[0].ocr is not None
    assert len(document.pages[0].ocr.blocks) > 0