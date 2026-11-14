
from PIL import Image

from backend.s2_preprocess import preprocess
from backend.shared.schemas.preprocessed import (
    PreprocessedDocument,
)


def test_preprocessed_schema(tmp_path):
    # 테스트용 이미지 생성
    input_path = tmp_path / "test.png"

    Image.new(
        "RGB",
        (1000, 600),
        "white",
    ).save(input_path)

    # 실제 전처리 실행
    result = preprocess(
        input_path,
        output_root=tmp_path / "storage",
    )

    # Pydantic 스키마 검증
    document = PreprocessedDocument.model_validate(result)

    assert document.document_id == result["document_id"]
    assert len(document.pages) == 1

    page = document.pages[0]

    assert page.page_number == 1
    assert page.original_size == (1000, 600)
    assert page.ocr is None
