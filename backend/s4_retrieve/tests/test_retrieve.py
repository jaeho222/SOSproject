"""④ 맥락 검색. 임베딩 모델 없이 ngram 벡터로 돈다."""

from datetime import date

import pytest

from s4_retrieve.embed import NgramEmbedder
from s4_retrieve.retriever import near, ocr_texts_from, retrieve
from s5_judge.inputs import parse_evidence


@pytest.fixture
def r4(session):
    return lambda payload: retrieve(session, payload, NgramEmbedder())


def ids(out, kind=None):
    return [e["id"] for e in out["evidence"] if kind is None or e["kind"] == kind]


def test_detect_format_and_date(r4):
    # ③ 탐지 출력 형식 (description / text / sources) + ① 메타 이름 (text / post_date / target_country)
    out = r4(
        {
            "text": "5월 한정! 탱크데이 텀블러",
            "candidates": [{"id": "t1", "text": "탱크데이", "description": "문구 속 표현", "sources": ["text"]}],
            "post_date": "2026-05-17",
            "target_country": "KR",
        }
    )
    assert "lex:탱크데이" in ids(out, "lexicon")
    assert "cal:05-18" in ids(out, "calendar")
    tank = [e for e in out["evidence"] if e["kind"] == "case" and "탱크데이" in e["title"]]
    assert tank and "date" in tank[0]["matched_from"]
    lex = next(e for e in out["evidence"] if e["id"] == "lex:탱크데이")
    assert {"copy", "t1"} <= set(lex["matched_from"])


def test_search_hints_are_searched(r4):
    # ③ 은 description 에 이름을 안 붙이므로 search_hints 로만 사전에 걸린다
    cand = {"id": "c1", "description": "붉은 원에서 줄이 사방으로 퍼지는 깃발", "sources": ["image"]}
    base = r4({"candidates": [cand]})
    hinted = r4({"candidates": [{**cand, "search_hints": ["탱크데이", "방사형 문양"]}]})
    assert "lex:탱크데이" not in ids(base, "lexicon")
    assert "lex:탱크데이" in ids(hinted, "lexicon")
    assert any("c1" in e["matched_from"] for e in hinted["evidence"] if e["id"] == "lex:탱크데이")


def test_lexicon_links_case_and_examples(r4):
    out = r4({"ocr_texts": ["홍어 택배 특가"]})
    assert "lex:홍어" in ids(out, "lexicon")
    assert any("홍어" in e["title"] for e in out["evidence"] if e["kind"] == "case")


def test_benign_copy_has_no_evidence(r4):
    out = r4({"ocr_texts": ["오늘만 1+1 특가", "봄맞이 신상 20% 할인", "가을 신메뉴 출시"], "post_date": "2026-09-01"})
    assert out["evidence"] == []


def test_country_filter_on_calendar(r4):
    assert r4({"post_date": "2026-08-15", "target_country": "JP"})["evidence"] == []
    assert "cal:08-15" in ids(r4({"post_date": "2026-08-15", "target_country": "KR"}))


def test_s5_parses_output(r4):
    out = r4({"text": "탱크데이", "post_date": "2026-05-18"})
    parsed = parse_evidence(out)
    assert {e.id for e in parsed.evidence} == set(ids(out))


def test_ocr_texts_from_preprocessed(r4):
    doc = {
        "document_id": "d",
        "pages": [
            {
                "page_number": 1,
                "ocr": {
                    "full_text": "홍어 택배 특가\n오늘만",
                    "blocks": [
                        {"text": "홍어 택배 특가", "confidence": 0.9, "bbox": [0, 0, 1, 1]},
                        {"text": "오늘만", "confidence": 0.9, "bbox": [0, 0, 1, 1]},
                    ],
                },
            },
            {"page_number": 2, "ocr": None},
            {"page_number": 3, "ocr": {"full_text": "홍어 택배 특가", "blocks": []}},
        ],
    }
    texts = ocr_texts_from(doc)
    assert texts == ["홍어 택배 특가", "오늘만"]
    assert "lex:홍어" in ids(r4({"ocr_texts": texts}))


def test_ocr_단어_단위로_잘려도_두_단어_표현을_잡는다(r4):
    out = r4({"ocr_texts": ["탱크데이", "책상에", "탁!", "가방에", "쏙!"]})
    assert "lex:책상에 탁" in ids(out, "lexicon")


def test_ocr_읽는_순서가_바뀌어도_표현을_잡는다(r4):
    # 실제 OCR 출력: '억'이 맨 뒤로 밀림
    out = r4({"ocr_texts": ["가격을", "탁", "치니", "소리", "나는", "할인", "억", "1월", "14일"]})
    assert "lex:탁 치니 억" in ids(out, "lexicon")


def test_부분_일치는_거른다(r4):
    out = r4({"ocr_texts": ["책상", "정리", "세트", "1억", "탁상", "달력"]})
    assert not ids(out, "lexicon")


def test_날짜만_맞고_문구가_무관하면_사례는_붙이지_않는다(r4):
    out = r4(
        {"ocr_texts": ["책상", "정리", "세트", "서랍", "탁상", "달력", "5월 18일 입고"], "post_date": "2026-05-17"}
    )
    assert "cal:05-18" in ids(out, "calendar")
    assert not ids(out, "case")
    assert not ids(out, "lexicon")


@pytest.mark.parametrize(
    "text",
    [
        "전 상품 6,250원",
        "62,500원 할인",
        "시즌오프 최대 62% 5일간",
        "갤럭시 S26 25% 할인",
        "보존 나만의 피부 루틴",
        "노르웨이 연어 노 무료배송",
        "노무사 상담 무료",
        "한남동 스토어 오픈",
        "페미닌 원피스",
        "개독서 모임",
    ],
)
def test_평범한_광고_문구는_사전에_걸리지_않는다(r4, text):
    out = r4({"text": text})
    assert not ids(out, "lexicon"), out["evidence"]
    assert not ids(out, "case"), out["evidence"]


@pytest.mark.parametrize(
    "text,term",
    [
        ("잊지 말자 625% 침투력", "625"),
        ("6 2 5 침투 작전", "625"),
        ("6·25 기념 할인", "625"),
        ("탱 크 데 이", "탱크데이"),
        ("홍.어 택배", "홍어"),
        ("존 나 싸다", "존나"),
        ("노무노무 착한 가격", "노무"),
    ],
)
def test_우회_표기는_계속_잡는다(r4, text, term):
    assert f"lex:{term}" in ids(r4({"text": text}), "lexicon")


@pytest.mark.parametrize(
    "spec,post,hit",
    [
        ("05-18", "2027-05-15", True),
        ("05-18", "2027-05-14", False),
        ("08-13~08-16", "2027-08-19", True),
        ("01-02", "2026-12-31", True),  # 해가 바뀌는 때
        ("", "2027-01-01", False),
    ],
)
def test_기념일은_앞뒤_3일까지_본다(spec, post, hit):
    assert near(spec, date.fromisoformat(post)) is hit


def test_벡터_검색이_실패하면_조용히_넘기지_않는다(session):
    class Broken(NgramEmbedder):
        def encode(self, texts):
            raise RuntimeError("모델 오류")

    with pytest.raises(RuntimeError):
        retrieve(session, {"text": "탱크데이"}, Broken())
    out = retrieve(session, {"text": "탱크데이", "post_date": "2027-05-17"}, Broken(), allow_partial=True)
    assert {"lex:탱크데이", "cal:05-18"} <= set(ids(out)) and out["warnings"]
