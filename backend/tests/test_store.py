"""맥락 DB. CI의 pgvector 이미지와 확장이 없는 PostgreSQL에서 같은 테스트가 돈다."""

import numpy as np
import pytest
from sqlalchemy import text

from s4_retrieve import store
from s4_retrieve.embed import NgramEmbedder
from s4_retrieve.load import load_context, load_examples
from s4_retrieve.retriever import retrieve


def test_search_matches_brute_force(session):
    """pgvector가 계산하든 numpy가 계산하든 순위와 점수가 같다."""
    e = NgramEmbedder()
    cases = store.entries(session, "case")
    matrix = e.encode([c["body"] for c in cases])
    for query in ("탱크 텀블러 5월 18일", "일본해로 표기한 지도", "한복 전광판", "봄 신메뉴"):
        scores = matrix @ e.encode([query])[0]
        found = store.search(session, e, query, "case", 5)
        np.testing.assert_allclose([f["score"] for f in found], np.sort(scores)[::-1][:5], atol=1e-4)
        assert found[0]["key"] == cases[int(np.argmax(scores))]["key"]


def test_empty_query_finds_nothing(session):
    assert store.search(session, NgramEmbedder(), "!!!", "case", 5) == []


def test_reload_changes_nothing_and_reembeds_only_edits(session):
    e = NgramEmbedder()
    assert store.embed_missing(session, e) == 0
    load_context(session)
    session.commit()
    assert store.embed_missing(session, e) == 0
    session.execute(
        text(
            "UPDATE context_entries SET body = body || ' 고침', updated_at = clock_timestamp() "
            "WHERE key = 'case:nec-video-2026'"
        )
    )
    session.commit()
    assert store.embed_missing(session, e) == 1
    load_context(session)
    store.embed_missing(session, e)


def test_new_entry_is_used_right_away_and_disabled_one_is_not(session):
    data = {"term": "테스트금지어", "categories": ["정치"], "meaning": "새 표현", "source": "https://example.com"}
    store.upsert(session, "lexicon", "lex:테스트금지어", data, "", ["정치"])
    session.commit()
    [found] = retrieve(session, {"text": "테스트금지어 특가"}, None)["evidence"]
    assert found["source"] == "https://example.com"
    load_context(session)  # 저장소 파일에 없는 항목은 꺼진다
    assert retrieve(session, {"text": "테스트금지어 특가"}, None)["evidence"] == []


@pytest.fixture
def examples(session):
    from pathlib import Path

    root = Path("s4_retrieve/tests/fixtures")
    n = load_examples(session, [root / f for f in ("kold_like.json", "unsmile_like.tsv", "kosbi_like.json")])
    store.embed_missing(session, NgramEmbedder())
    yield n
    session.execute(text("DELETE FROM context_entries WHERE kind = 'example'"))
    session.commit()


def test_examples_only_support_matched_words(session, examples):
    assert examples == 11
    out = retrieve(session, {"ocr_texts": ["홍어 택배 특가"]}, NgramEmbedder())
    found = [e for e in out["evidence"] if e["kind"] == "example"]
    assert found and all("홍어" in e["text"] for e in found)
    assert out["category_vote"] == {"지역": 1.0}
