import json
import uuid
from pathlib import Path

from PIL import Image

from s2_preprocess.convert import convert_to_png
from s2_preprocess.resize import resize_image


def preprocess(file_path, output_root=None, dpi=200, document_id=None, max_pages=20):
    """
    입력 파일을 페이지별 PNG로 변환하고
    모델용 축소 이미지를 생성한다.

    OCR은 별도 함수로 실행하며,
    실제 병렬 처리는 상위 파이프라인에서 담당한다.
    """
    if output_root is None:
        output_root = Path(__file__).resolve().parents[2] / "storage"

    document_id = document_id or f"doc_{uuid.uuid4().hex[:12]}"
    output_dir = Path(output_root) / document_id

    original_dir = output_dir / "original"
    model_dir = output_dir / "model"

    original_paths = convert_to_png(
        file_path,
        original_dir,
        dpi=dpi,
        max_pages=max_pages,
    )

    pages = []

    for page_number, original_path in enumerate(original_paths, start=1):
        model_path = model_dir / f"page_{page_number:03d}_model.png"

        info = resize_image(
            original_path,
            model_path,
            max_size=1536,
        )

        # 목록과 비교 화면에 쓰는 작은 그림
        with Image.open(model_path) as image:
            image.thumbnail((480, 480))
            image.convert("RGB").save(output_dir / f"thumb_{page_number:03d}.jpg", quality=82)

        pages.append(
            {
                "page_number": page_number,
                "original_image": str(Path(original_path)),
                "model_image": str(model_path),
                "original_size": info["original_size"],
                "model_size": info["resized_size"],
                "ocr": None,
            }
        )

    result = {
        "document_id": document_id,
        "pages": pages,
    }

    output_dir.mkdir(parents=True, exist_ok=True)

    with open(
        output_dir / "preprocessed.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(result, file, ensure_ascii=False, indent=2)

    return result


def run_document_ocr(preprocessed):
    """
    전처리가 끝난 문서에 OCR을 실행한다.

    이미지 탐지와 별도 작업으로 실행할 수 있다.
    """

    if not preprocessed.get("pages"):
        raise ValueError("OCR을 실행할 페이지가 없습니다.")
    # OCR을 실행할 때만 PaddleOCR을 불러온다.
    from paddleocr import PaddleOCR

    from s2_preprocess.ocr import extract_text

    engine = PaddleOCR(
        lang="korean",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,
    )

    for page in preprocessed["pages"]:
        page["ocr"] = extract_text(
            page["original_image"],
            ocr_engine=engine,
        )

    output_dir = Path(preprocessed["pages"][0]["original_image"]).parent.parent

    with open(
        output_dir / "ocr_result.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            preprocessed,
            file,
            ensure_ascii=False,
            indent=2,
        )

    return preprocessed
