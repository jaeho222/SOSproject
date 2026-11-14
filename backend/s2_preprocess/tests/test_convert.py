
import pymupdf as fitz
from PIL import Image
import pytest


from backend.s2_preprocess.convert import convert_to_png


def test_jpg_to_png(tmp_path):
    # 테스트용 JPG 생성
    input_path = tmp_path / "sample.jpg"
    Image.new("RGB", (800, 600), "white").save(input_path)

    # PNG 변환
    output_paths = convert_to_png(
        input_path,
        tmp_path / "output"
    )

    assert len(output_paths) == 1

    with Image.open(output_paths[0]) as image:
        assert image.format == "PNG"
        assert image.size == (800, 600)


def test_pdf_to_png(tmp_path):
    # 테스트용 2페이지 PDF 생성
    input_path = tmp_path / "sample.pdf"

    with fitz.open() as pdf:
        pdf.new_page(width=300, height=400)
        pdf.new_page(width=300, height=400)
        pdf.save(input_path)

    # PNG 변환
    output_paths = convert_to_png(
        input_path,
        tmp_path / "output"
    )

    assert len(output_paths) == 2

    for path in output_paths:
        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.width > 0
            assert image.height > 0


def test_corrupted_jpeg(tmp_path):
    fake_image = tmp_path / "broken.jpg"
    fake_image.write_bytes(b"not a real jpeg")

    with pytest.raises(Exception):
        convert_to_png(
            fake_image,
            tmp_path / "output",
        )
        
def test_transparent_png_preserves_black_foreground(tmp_path):
    from PIL import Image

    input_path = tmp_path / "transparent.png"
    output_dir = tmp_path / "output"

    image = Image.new(
        "RGBA",
        (100, 100),
        (0, 0, 0, 0),
    )

    # 검은색 불투명 영역
    for x in range(30, 70):
        for y in range(30, 70):
            image.putpixel((x, y), (0, 0, 0, 255))

    image.save(input_path)

    paths = convert_to_png(input_path, output_dir)

    with Image.open(paths[0]) as result:
        assert result.mode == "RGB"

        # 투명 배경은 흰색
        assert result.getpixel((0, 0)) == (255, 255, 255)

        # 검은색 전경은 그대로
        assert result.getpixel((50, 50)) == (0, 0, 0)
        
def test_transparent_webp_preserves_black_foreground(tmp_path):
    from PIL import Image

    input_path = tmp_path / "transparent.webp"
    output_dir = tmp_path / "output"

    image = Image.new("RGBA", (100, 100), (0, 0, 0, 0))

    for x in range(30, 70):
        for y in range(30, 70):
            image.putpixel((x, y), (0, 0, 0, 255))

    image.save(input_path, format="WEBP", lossless=True)

    paths = convert_to_png(input_path, output_dir)

    with Image.open(paths[0]) as result:
        assert result.mode == "RGB"
        assert result.getpixel((0, 0)) == (255, 255, 255)
        assert result.getpixel((50, 50)) == (0, 0, 0)