"""API 호출 없는 ③ 테스트: 좌표 변환 · ② 입력 연결 · 합치기."""

import pytest
from PIL import Image

from s3_detect import detect as det
from s3_detect import zoom as zm
from s3_detect.detect import EXAONE_SCHEMA, DetectError, DetectPage, _xy_to_yx, assemble, detect_page, from_preprocessed
from s3_detect.merge import merge
from shared.schemas.candidates import Candidate, Category, Source
from shared.schemas.preprocessed import PreprocessedDocument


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
    doc = PreprocessedDocument(
        document_id="d1",
        pages=[
            {
                "page_number": 2,
                "original_image": "b.png",
                "model_image": "b_s.png",
                "original_size": (10, 10),
                "model_size": (5, 5),
            },
            {
                "page_number": 1,
                "original_image": "a.png",
                "model_image": "a_s.png",
                "original_size": (10, 10),
                "model_size": (5, 5),
                "ocr": {
                    "image_path": "a_s.png",
                    "full_text": "x",
                    "blocks": [
                        {"text": " 탱크데이 ", "confidence": 0.9, "bbox": (0, 0, 1, 1)},
                        {"text": "탱크데이", "confidence": 0.9, "bbox": (0, 0, 1, 1)},
                    ],
                },
            },
        ],
    )
    doc_id, pages = from_preprocessed(doc)
    assert doc_id == "d1"
    assert [p.page for p in pages] == [0, 1]  # ② 1부터 → ③ 0부터, 순서 정렬
    assert pages[0].original_path == "a.png" and pages[0].resized_path == "a_s.png"
    assert pages[0].ocr_lines == ["탱크데이"]  # 공백 정리 · 중복 제거
    assert from_preprocessed(doc.model_dump())[1][1].page == 1  # dict 도 받는다


def _c(src, cat, bbox, text=None):
    return Candidate(
        id="x",
        page=0,
        category=cat,
        description="d",
        text=text,
        bbox=bbox,
        small_detail=False,
        certain=True,
        search_hints=[],
        sources=[src],
    )


def test_merge_same_element_from_two_paths():
    a = [_c(Source.carbon, Category.symbol, [915, 875, 955, 950])]
    b = [
        _c(Source.exaone, Category.symbol, [914, 874, 956, 951]),
        _c(Source.exaone, Category.text, [67, 78, 125, 698], "5월 18일 탱크데이"),
    ]
    out = merge([a, b])
    assert len(out) == 2
    assert out[0].sources == [Source.carbon, Source.exaone]


def test_merge_shifted_small_symbol():
    """EXAONE 깃발 bbox 가 세로로 밀려 IoU 0 이어도 같은 요소로 합친다."""
    out = merge(
        [
            [_c(Source.carbon, Category.symbol, [916, 874, 956, 950])],
            [_c(Source.exaone, Category.symbol, [863, 870, 913, 956])],
        ]
    )
    assert len(out) == 1


def test_merge_keeps_distinct_objects():
    """원통 3개 묶음(Carbon)과 왼쪽 원통 하나(EXAONE)는 다른 요소로 둔다."""
    out = merge(
        [
            [_c(Source.carbon, Category.object, [345, 155, 630, 857])],
            [_c(Source.exaone, Category.object, [342, 156, 608, 289])],
        ]
    )
    assert len(out) == 2


# --- PR #6 리뷰 (Codex) 재현 사례 -------------------------------------------------

_RES = {
    "scene": "s",
    "texts": [{"text": "rising sun", "bbox": [100, 600, 300, 800]}],
    "candidates": [
        {
            "category": "symbol",
            "description": "붉은 원",
            "bbox": [10, 10, 50, 50],
            "small_detail": False,
            "certain": True,
            "search_hints": [],
        }
    ],
}


@pytest.fixture
def page(tmp_path):
    p = tmp_path / "a.png"
    Image.new("RGB", (100, 100), "white").save(p)
    return DetectPage(original_path=str(p))


def _boom(*a, **k):
    raise det.gemini.GeminiError("HTTP 503")


def test_general_failure_keeps_korea_result(page, monkeypatch):
    monkeypatch.setattr(det.gemini, "generate_json", _boom)
    monkeypatch.setattr(det, "_korea_path", lambda png, ex: (_RES, {"elapsed": 1}, Source.carbon_korea))
    scene, cands, trace = detect_page(page, use_exaone=False, zoom=False, log=lambda *a: None)
    assert len(cands) == 1 and cands[0].sources == [Source.carbon_korea]
    assert scene.scene == "s"
    assert any(t.get("error") for t in trace)


def test_all_paths_failed_raises(page, monkeypatch):
    monkeypatch.setattr(det.gemini, "generate_json", _boom)
    monkeypatch.setattr(det, "_korea_path", _boom)
    with pytest.raises(DetectError):
        detect_page(page, use_exaone=False, zoom=False, log=lambda *a: None)


def test_model_read_texts_reach_ocr_texts(page, monkeypatch):
    monkeypatch.setattr(det.gemini, "generate_json", lambda *a, **k: (_RES, {"elapsed": 1}))
    page.ocr_lines = ["Rising sun"]  # 대소문자만 다르면 다른 글자로 본다 (그대로 둠)
    scene, found, _ = detect_page(page, korea=False, zoom=False)
    cands = assemble(
        "d1", [page], [{"scene": scene.model_dump(), "candidates": [c.model_dump() for c in found], "trace": []}]
    )
    assert "rising sun" in cands.ocr_texts and cands.ocr_texts[0] == "Rising sun"


def test_zoom_correction_updates_text(monkeypatch):
    c = _c(Source.carbon, Category.date_number, [10, 10, 50, 50], "518")
    monkeypatch.setattr(
        zm.gemini,
        "generate_json",
        lambda *a, **k: (
            {
                "description": "510 이라는 숫자",
                "matches_previous": False,
                "correction": "518 아님",
                "text": "510",
                "certain": True,
                "search_hints": [],
            },
            {"elapsed": 1},
        ),
    )
    out, _ = zm.recheck(c, Image.new("RGB", (100, 100)), b"", "low")
    assert out.text == "510"


def test_merge_short_substring_not_same():
    out = merge(
        [
            [
                _c(Source.carbon, Category.text, [0, 0, 100, 100], "5"),
                _c(Source.carbon, Category.date_number, [800, 800, 900, 900], "518"),
            ]
        ]
    )
    assert len(out) == 2


def test_merge_same_text_far_apart_not_same():
    out = merge(
        [
            [
                _c(Source.carbon, Category.text, [0, 0, 50, 300], "50% 할인"),
                _c(Source.carbon, Category.text, [900, 0, 950, 300], "50% 할인"),
            ]
        ]
    )
    assert len(out) == 2


def test_merge_near_rule_not_within_same_path():
    out = merge(
        [
            [
                _c(Source.carbon, Category.symbol, [100, 100, 140, 140]),
                _c(Source.carbon, Category.symbol, [100, 150, 140, 190]),
            ]
        ]
    )
    assert len(out) == 2


def test_progress_reports_each_path(page, monkeypatch):
    """화면 진행 표시: 두 경로가 시작·끝날 때 알리고, 실패한 경로는 error 로."""
    monkeypatch.setattr(det.gemini, "generate_json", _boom)
    monkeypatch.setattr(det, "_korea_path", lambda png, ex: (_RES, {"elapsed": 1}, Source.carbon_korea))
    events = []
    detect_page(
        page,
        use_exaone=False,
        zoom=False,
        log=lambda *a: None,
        progress=lambda step, status, **info: events.append((step, status, info)),
    )
    assert ("general", "running", {"page": 0}) in events and ("korea", "running", {"page": 0}) in events
    assert ("general", "error", {"page": 0}) in events
    assert ("korea", "done", {"page": 0, "count": 1}) in events


def test_broken_progress_callback_does_not_stop_detect(page, monkeypatch):
    monkeypatch.setattr(det.gemini, "generate_json", lambda *a, **k: (_RES, {"elapsed": 1}))
    monkeypatch.setattr(det, "_korea_path", lambda png, ex: (_RES, {"elapsed": 1}, Source.carbon_korea))

    def bad(*a, **k):
        raise RuntimeError("화면 쪽 오류")

    scene, cands, trace = detect_page(page, use_exaone=False, zoom=False, log=lambda *a: None, progress=bad)
    assert cands
