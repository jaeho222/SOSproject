from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

pytest.importorskip("paddleocr")

from s2_preprocess.ocr import extract_text  # noqa: E402


def test_korean_ocr(tmp_path):
    image_path = tmp_path / "korean_test.png"

    # 테스트 이미지 생성
    image = Image.new("RGB", (1000, 300), "white")
    draw = ImageDraw.Draw(image)

    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

    if not Path(font_path).exists():
        import pytest

        pytest.skip("NanumGothic 폰트가 설치되어 있지 않습니다.")

    font = ImageFont.truetype(font_path, 60)

    draw.text(
        (100, 100),
        "한국 전통문화 축제",
        font=font,
        fill="black",
    )

    image.save(image_path)

    # OCR 실행
    result = extract_text(image_path)

    print("\nOCR 결과:", result)

    assert "full_text" in result
    assert "blocks" in result
    assert len(result["blocks"]) > 0

    for block in result["blocks"]:
        assert "text" in block
        assert "confidence" in block
        assert "bbox" in block
        assert len(block["bbox"]) == 4
