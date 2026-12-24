from pathlib import Path

import pillow_heif
import pymupdf as fitz
from PIL import Image, ImageOps

# HEIC/HEIF 이미지도 Pillow에서 열 수 있도록 등록
pillow_heif.register_heif_opener()


SUPPORTED_IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"}


# 압축을 풀면 메모리를 다 쓰는 그림(decompression bomb)을 막는다
MAX_PIXELS = 60_000_000


def convert_to_png(file_path, output_dir, dpi=200, max_pages=20):
    """
    PDF 또는 이미지 파일을 PNG로 변환한다.

    Args:
        file_path: 입력 파일 경로
        output_dir: PNG 저장 폴더
        dpi: PDF 렌더링 해상도

    Returns:
        생성된 PNG 파일 경로 리스트
    """

    file_path = Path(file_path)
    output_dir = Path(output_dir)

    if not file_path.is_file():
        raise FileNotFoundError(f"입력 파일이 없습니다: {file_path}")

    if dpi <= 0:
        raise ValueError("dpi는 0보다 커야 합니다.")

    output_dir.mkdir(parents=True, exist_ok=True)

    extension = file_path.suffix.lower()
    output_paths = []

    if extension == ".pdf":
        with fitz.open(file_path) as pdf:
            if pdf.page_count == 0:
                raise ValueError("페이지가 없는 PDF입니다.")
            if pdf.page_count > max_pages:
                raise ValueError(f"PDF는 {max_pages}쪽까지 검사할 수 있습니다. ({pdf.page_count}쪽)")

            for index, page in enumerate(pdf):
                # 도면처럼 큰 종이는 해상도를 낮춰 같은 픽셀 한도를 지킨다
                pixels = page.rect.width * page.rect.height * (dpi / 72) ** 2
                page_dpi = int(dpi * min(1, (MAX_PIXELS / max(pixels, 1)) ** 0.5))
                pixmap = page.get_pixmap(dpi=max(page_dpi, 1), colorspace=fitz.csRGB, alpha=False)

                output_path = output_dir / f"page_{index + 1:03d}.png"

                pixmap.save(str(output_path))
                output_paths.append(str(output_path))

    elif extension in SUPPORTED_IMAGES:
        with Image.open(file_path) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError(f"이미지가 너무 큽니다. 가로×세로 {MAX_PIXELS // 10_000:,}만 픽셀까지 됩니다.")
            image = ImageOps.exif_transpose(image)

            # 알파 채널 또는 팔레트 투명도 처리
            if "A" in image.getbands() or "transparency" in image.info:
                rgba = image.convert("RGBA")

                background = Image.new(
                    "RGBA",
                    rgba.size,
                    (255, 255, 255, 255),
                )

                image = Image.alpha_composite(
                    background,
                    rgba,
                ).convert("RGB")
            else:
                image = image.convert("RGB")

            output_path = output_dir / "page_001.png"
            image.save(output_path, format="PNG")

            output_paths.append(str(output_path))

    else:
        raise ValueError(f"지원하지 않는 파일 형식입니다: {extension}")

    return output_paths
