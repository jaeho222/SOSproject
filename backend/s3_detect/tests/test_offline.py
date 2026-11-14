"""API 호출 없는 ③ 테스트: 좌표 변환 · ② 입력 연결 · 합치기."""
from shared.schemas.candidates import Candidate, Category, Source
from shared.schemas.preprocessed import PreprocessedDocument
from s3_detect.detect import EXAONE_SCHEMA, _xy_to_yx, from_preprocessed
from s3_detect.merge import merge


def test_exaone_bbox_is_converted_to_yx():
    res = {"candidates": [{"bbox": [10, 20, 30, 40]}], "texts": [{"text": "a", "bbox": [1, 2, 3, 4]}]}
    out = _xy_to_yx(res)
    assert out["candidates"][0]["bbox"] == [20, 10, 40, 30]
    assert out["texts"][0]["bbox"] == [2, 1, 4, 3]


def test_exaone_schema_requires_bbox_and_text():
    item = EXAONE_SCHEMA["properties"]["candidates"]["items"]
    assert {"bbox", "text"} <= set(item["required"])
    assert item["properties"]["bbox"]["minItems"] == 4


def test_from_preprocessed_pages_and_ocr():
    doc = PreprocessedDocument(document_id="d1", pages=[
        {"page_number": 2, "original_image": "b.png", "model_image": "b_s.png",
         "original_size": (10, 10), "model_size": (5, 5)},
        {"page_number": 1, "original_image": "a.png", "model_image": "a_s.png",
         "original_size": (10, 10), "model_size": (5, 5),
         "ocr": {"image_path": "a_s.png", "full_text": "x", "blocks": [
             {"text": " 탱크데이 ", "confidence": 0.9, "bbox": (0, 0, 1, 1)},
             {"text": "탱크데이", "confidence": 0.9, "bbox": (0, 0, 1, 1)}]}},
    ])
    doc_id, pages = from_preprocessed(doc)
    assert doc_id == "d1"
    assert [p.page for p in pages] == [0, 1]                 # ② 1부터 → ③ 0부터, 순서 정렬
    assert pages[0].original_path == "a.png" and pages[0].resized_path == "a_s.png"
    assert pages[0].ocr_lines == ["탱크데이"]                 # 공백 정리 · 중복 제거
    assert from_preprocessed(doc.model_dump())[1][1].page == 1   # dict 도 받는다


def _c(src, cat, bbox, text=None):
    return Candidate(id="x", page=0, category=cat, description="d", text=text, bbox=bbox,
                     small_detail=False, certain=True, search_hints=[], sources=[src])


def test_merge_same_element_from_two_paths():
    a = [_c(Source.carbon, Category.symbol, [915, 875, 955, 950])]
    b = [_c(Source.exaone, Category.symbol, [914, 874, 956, 951]),
         _c(Source.exaone, Category.text, [67, 78, 125, 698], "5월 18일 탱크데이")]
    out = merge([a, b])
    assert len(out) == 2
    assert out[0].sources == [Source.carbon, Source.exaone]
