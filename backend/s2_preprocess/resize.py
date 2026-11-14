
from pathlib import Path
from PIL import Image


def resize_image(input_path, output_path, max_size=1536):
    """
    원본 비율을 유지하면서 이미지를 축소한다.
    원본 파일은 수정하지 않는다.

    Returns:
        원본/축소 이미지 크기 및 배율 정보
    """
    if max_size <= 0:
        raise ValueError("max_size는 0보다 커야 합니다.")

    input_path = Path(input_path)
    output_path = Path(output_path)

    with Image.open(input_path) as image:
        original_width, original_height = image.size

        scale = min(
            1.0,
            max_size / max(original_width, original_height)
        )

        new_width = max(1, round(original_width * scale))
        new_height = max(1, round(original_height * scale))

        resized = image.resize(
            (new_width, new_height),
            Image.Resampling.LANCZOS
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        resized.save(output_path, format="PNG")

    return {
        "original_path": str(input_path),
        "resized_path": str(output_path),
        "original_size": [original_width, original_height],
        "resized_size": [new_width, new_height],
        "scale_x": new_width / original_width,
        "scale_y": new_height / original_height,
    }


def bbox_to_original(bbox, original_size, resized_size):
    """
    축소 이미지의 bbox를 원본 이미지 좌표로 변환한다.

    bbox: [x1, y1, x2, y2]
    """
    original_width, original_height = original_size
    resized_width, resized_height = resized_size

    if min(original_width, original_height,
           resized_width, resized_height) <= 0:
        raise ValueError("이미지 크기는 0보다 커야 합니다.")

    x1, y1, x2, y2 = bbox

    scale_x = original_width / resized_width
    scale_y = original_height / resized_height

    return [
        max(0, min(original_width, round(x1 * scale_x))),
        max(0, min(original_height, round(y1 * scale_y))),
        max(0, min(original_width, round(x2 * scale_x))),
        max(0, min(original_height, round(y2 * scale_y))),
    ]
