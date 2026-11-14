
from PIL import Image

from backend.s2_preprocess.resize import (
    resize_image,
    bbox_to_original,
)


def test_resize_image(tmp_path):
    original = tmp_path / "original.png"
    resized = tmp_path / "resized.png"

    Image.new("RGB", (3000, 2000), "white").save(original)

    result = resize_image(original, resized)

    assert result["original_size"] == [3000, 2000]
    assert result["resized_size"] == [1536, 1024]
    assert resized.exists()

    # 원본이 변경되지 않았는지 확인
    with Image.open(original) as image:
        assert image.size == (3000, 2000)


def test_bbox_to_original():
    bbox = [100, 200, 500, 600]

    result = bbox_to_original(
        bbox,
        original_size=[3000, 2000],
        resized_size=[1500, 1000],
    )

    assert result == [200, 400, 1000, 1200]
