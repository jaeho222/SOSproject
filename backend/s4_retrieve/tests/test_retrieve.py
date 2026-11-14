"""④ retrieve() 동작과 ⑤ 입력 형식 호환 확인. 임베딩 모델 없이 TF-IDF 인덱스로 돈다."""
import glob
from pathlib import Path

import pytest

import s4_retrieve.retrieve as r4
from s4_retrieve.rag.retriever import build_index

HERE = Path(__file__).resolve().parent
ENTRIES = sorted(glob.glob(str(HERE.parent / "context_db" / "entries" / "*.json")))
DATASETS = [str(HERE / "fixtures" / n) for n in ("kold_like.json", "unsmile_like.tsv", "kosbi_like.json")]


@pytest.fixture(scope="module", autouse=True)
def index(tmp_path_factory):
    out = tmp_path_factory.mktemp("idx")
    build_index(ENTRIES + DATASETS, str(out), backend="tfidf", min_lex_freq=10**9, log=lambda *a: None)
    mp = pytest.MonkeyPatch()
    mp.setenv("RAG_INDEX", str(out))
    mp.setattr(r4, "_retriever", None)
    yield out
    mp.undo()


def ids(out, kind=None):
    return [e["id"] for e in out["evidence"] if kind is None or e["kind"] == kind]


def test_detect_format_and_date():
    # ③ 탐지 출력 형식 (description / text / sources) + ① 메타 이름 (text / post_date / target_country)
    out = r4.retrieve({
        "text": "5월 한정! 탱크데이 텀블러",
        "candidates": [{"id": "t1", "text": "탱크데이", "description": "문구 속 표현", "sources": ["text"]}],
        "post_date": "2026-05-17", "target_country": "KR",
    })
    assert "lex:탱크데이" in ids(out, "lexicon")
    assert "cal:05-18" in ids(out, "calendar")
    tank = [e for e in out["evidence"] if e["kind"] == "case" and "탱크데이" in e["title"]]
    assert tank and "date" in tank[0]["matched_from"]
    lex = next(e for e in out["evidence"] if e["id"] == "lex:탱크데이")
    assert {"copy", "t1"} <= set(lex["matched_from"])


def test_lexicon_links_case_and_examples():
    out = r4.retrieve({"ocr_texts": ["홍어 택배 특가"]})
    assert "lex:홍어" in ids(out, "lexicon")
    assert any("홍어" in e["title"] for e in out["evidence"] if e["kind"] == "case")
    assert all("홍어" in e["text"] for e in out["evidence"] if e["kind"] == "example")


def test_benign_copy_has_no_evidence():
    out = r4.retrieve({"ocr_texts": ["오늘만 1+1 특가", "봄맞이 신상 20% 할인", "가을 신메뉴 출시"],
                       "post_date": "2026-09-01"})
    assert out["evidence"] == []


def test_country_filter_on_calendar():
    assert r4.retrieve({"post_date": "2026-08-15", "target_country": "JP"})["evidence"] == []
    assert "cal:08-15" in ids(r4.retrieve({"post_date": "2026-08-15", "target_country": "KR"}))


def test_s5_parses_output():
    s5 = pytest.importorskip("s5_judge.inputs")
    out = r4.retrieve({"text": "탱크데이", "post_date": "2026-05-18"})
    parsed = s5.parse_evidence(out)
    assert {e.id for e in parsed.evidence} == set(ids(out))


def test_ocr_texts_from_preprocessed():
    doc = {"document_id": "d", "pages": [
        {"page_number": 1, "ocr": {"full_text": "홍어 택배 특가\n오늘만", "blocks": [
            {"text": "홍어 택배 특가", "confidence": 0.9, "bbox": [0, 0, 1, 1]},
            {"text": "오늘만", "confidence": 0.9, "bbox": [0, 0, 1, 1]}]}},
        {"page_number": 2, "ocr": None},
        {"page_number": 3, "ocr": {"full_text": "홍어 택배 특가", "blocks": []}},
    ]}
    texts = r4.ocr_texts_from(doc)
    assert texts == ["홍어 택배 특가", "오늘만"]
    assert "lex:홍어" in ids(r4.retrieve({"ocr_texts": texts}))


def test_ocr_단어_단위로_잘려도_두_단어_표현을_잡는다():
    out = r4.retrieve({"ocr_texts": ["탱크데이", "책상에", "탁!", "가방에", "쏙!"]})
    assert "lex:책상에 탁" in ids(out, "lexicon")


def test_ocr_읽는_순서가_바뀌어도_표현을_잡는다():
    # 실제 OCR 출력: '억'이 맨 뒤로 밀림
    out = r4.retrieve({"ocr_texts": ["가격을", "탁", "치니", "소리", "나는", "할인", "억", "1월", "14일"]})
    assert "lex:탁 치니 억" in ids(out, "lexicon")


def test_부분_일치는_거른다():
    out = r4.retrieve({"ocr_texts": ["책상", "정리", "세트", "1억", "탁상", "달력"]})
    assert not ids(out, "lexicon")


def test_날짜만_맞고_문구가_무관하면_사례는_붙이지_않는다():
    out = r4.retrieve({"ocr_texts": ["책상", "정리", "세트", "서랍", "탁상", "달력", "5월 18일 입고"],
                       "post_date": "2026-05-17"})
    assert "cal:05-18" in ids(out, "calendar")
    assert not ids(out, "case")
    assert not ids(out, "lexicon")


def test_인덱스가_없어도_예외_없이_기념일과_경고를_돌려준다(monkeypatch, tmp_path):
    monkeypatch.setenv("RAG_INDEX", str(tmp_path / "없는폴더"))
    monkeypatch.setattr(r4, "_retriever", None)
    monkeypatch.setattr(r4, "_load_error", None)
    out = r4.retrieve({"ocr_texts": ["탱크데이"], "post_date": "2026-05-17"})
    assert "cal:05-18" in ids(out, "calendar")
    assert out["warnings"] and "인덱스" in out["warnings"][0]
    from s5_judge.inputs import parse_evidence
    assert parse_evidence(out).evidence   # ⑤ 가 그대로 받는다
