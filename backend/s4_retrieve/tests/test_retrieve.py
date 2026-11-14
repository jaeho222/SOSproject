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


def test_search_hints_are_searched():
    # ③ 은 description 에 이름을 안 붙이므로 search_hints 로만 사전에 걸린다
    cand = {"id": "c1", "description": "붉은 원에서 줄이 사방으로 퍼지는 깃발", "sources": ["image"]}
    base = r4.retrieve({"candidates": [cand]})
    hinted = r4.retrieve({"candidates": [{**cand, "search_hints": ["탱크데이", "방사형 문양"]}]})
    assert "lex:탱크데이" not in ids(base, "lexicon")
    assert "lex:탱크데이" in ids(hinted, "lexicon")
    assert any("c1" in e["matched_from"] for e in hinted["evidence"] if e["id"] == "lex:탱크데이")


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


@pytest.mark.parametrize("text", ["전 상품 6,250원", "62,500원 할인", "시즌오프 최대 62% 5일간", "갤럭시 S26 25% 할인",
                                  "보존 나만의 피부 루틴", "노르웨이 연어 노 무료배송", "노무사 상담 무료",
                                  "한남동 스토어 오픈", "페미닌 원피스", "개독서 모임"])
def test_평범한_광고_문구는_사전에_걸리지_않는다(text):
    out = r4.retrieve({"text": text})
    assert not ids(out, "lexicon"), out["evidence"]
    assert not ids(out, "case"), out["evidence"]


@pytest.mark.parametrize("text,term", [("잊지 말자 625% 침투력", "625"), ("6 2 5 침투 작전", "625"), ("6·25 기념 할인", "625"),
                                       ("탱 크 데 이", "탱크데이"), ("홍.어 택배", "홍어"), ("존 나 싸다", "존나"),
                                       ("노무노무 착한 가격", "노무")])
def test_우회_표기는_계속_잡는다(text, term):
    assert f"lex:{term}" in ids(r4.retrieve({"text": text}), "lexicon")


# ---- Supabase (context_entries) 연동: 실제 서버 대신 응답을 흉내 낸다 ----

def _fake_db(monkeypatch, rows):
    from s4_retrieve.context_db import remote
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "anon")
    monkeypatch.setenv("SUPABASE_CACHE_SEC", "0")
    remote.reset()
    monkeypatch.setattr(r4, "_applied", None)
    monkeypatch.setattr(remote, "_http_get", rows if callable(rows) else (lambda *a, **k: rows))
    yield_ = remote
    return yield_


def test_DB에_추가한_사전_표현과_사례와_기념일이_바로_반영된다(monkeypatch):
    rows = [
        {"id": 1, "kind": "lexicon", "data": {"표현": "테스트금지어", "카테고리": ["정치"], "의미": "DB에서 추가한 표현", "중의적": False}},
        {"id": 2, "kind": "case", "data": {"사례명": "DB 신규 사례 테스트금지어 논란", "문제요소": "테스트금지어 사용", "설명": "테스트금지어를 광고에 써서 논란",
                                           "카테고리": ["정치"], "관련 키워드": ["테스트금지어"]}},
        {"id": 3, "kind": "calendar", "data": {"날짜": "09-09", "이름": "DB 기념일", "카테고리": ["정치"], "국가": ["KR"], "설명": "DB 에서 추가"}},
    ]
    _fake_db(monkeypatch, rows)
    out = r4.retrieve({"text": "테스트금지어 특가", "post_date": "2026-09-09"})
    assert "lex:테스트금지어" in ids(out, "lexicon")
    assert any("DB 신규 사례" in e["title"] for e in out["evidence"] if e["kind"] == "case")
    assert "cal:09-09" in ids(out, "calendar")
    assert "warnings" not in out
    # DB 항목이 인덱스의 로컬 항목을 대체한다 (탱크데이 표현은 더 이상 없음)
    assert "lex:탱크데이" not in ids(r4.retrieve({"text": "탱크데이"}), "lexicon")


def test_DB가_안되면_로컬_항목으로_계속_진행한다(monkeypatch):
    import urllib.error
    def boom(*a, **k):
        raise urllib.error.URLError("연결 안 됨")
    _fake_db(monkeypatch, boom)
    monkeypatch.setattr(r4, "_retriever", None)   # 로컬 인덱스를 새로 불러온 상태에서 시작
    out = r4.retrieve({"text": "탱크데이 텀블러", "post_date": "2026-05-17"})
    assert "lex:탱크데이" in ids(out, "lexicon") and "cal:05-18" in ids(out, "calendar")


def test_DB표가_비어_있으면_로컬_항목을_그대로_쓴다(monkeypatch):
    _fake_db(monkeypatch, [])
    monkeypatch.setattr(r4, "_retriever", None)
    assert "lex:탱크데이" in ids(r4.retrieve({"text": "탱크데이"}), "lexicon")


def test_개인_env가_공용_env보다_우선한다(tmp_path, monkeypatch):
    monkeypatch.delenv("ZZ_TEST_A", raising=False)
    monkeypatch.delenv("ZZ_TEST_B", raising=False)
    (tmp_path / ".env").write_text("ZZ_TEST_A=개인\n", encoding="utf-8")
    (tmp_path / ".env.shared").write_text('ZZ_TEST_A=공용\nZZ_TEST_B="공용B"\n', encoding="utf-8")
    r4._load_dotenv(tmp_path / ".env")
    r4._load_dotenv(tmp_path / ".env.shared")
    import os
    assert os.environ["ZZ_TEST_A"] == "개인" and os.environ["ZZ_TEST_B"] == "공용B"
    monkeypatch.delenv("ZZ_TEST_A"); monkeypatch.delenv("ZZ_TEST_B")

