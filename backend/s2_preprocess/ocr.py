from pathlib import Path

from paddleocr import PaddleOCR


def extract_text(image_path, ocr_engine=None):
    """
    PNG 이미지에서 한국어 텍스트와 bbox를 추출한다.

    bbox는 입력 이미지의 픽셀 좌표 기준이다.
    원본 PNG를 입력하면 원본 좌표가 된다.
    """
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(f"이미지 파일이 없습니다: {image_path}")

    if ocr_engine is None:
        ocr_engine = PaddleOCR(
            lang="korean",
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            enable_mkldnn=False,
        )

    results = ocr_engine.predict(input=str(image_path))

    blocks = []

    for result in results:
        data = result.json
        data = data.get("res", data)

        texts = data.get("rec_texts", [])
        scores = data.get("rec_scores", [])
        polygons = data.get("rec_polys", [])

        for text, score, polygon in zip(texts, scores, polygons, strict=False):
            if not text.strip():
                continue

            xs = [int(point[0]) for point in polygon]
            ys = [int(point[1]) for point in polygon]

            blocks.append(
                {
                    "text": text,
                    "confidence": float(score),
                    "bbox": [
                        min(xs),
                        min(ys),
                        max(xs),
                        max(ys),
                    ],
                }
            )

    return {
        "image_path": str(image_path),
        "full_text": "\n".join(block["text"] for block in blocks),
        "blocks": blocks,
    }
