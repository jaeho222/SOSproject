import pytest

from s3_detect.clients.gemini import _reply
from shared import llm
from shared.llm import BudgetExceeded, MissingKey, Reply, Retryable, Truncated, call, cost_usd, observe


def test_each_retry_is_checked_and_recorded():
    checks, records = [], []
    answers = iter([Retryable("503"), Reply("ok", "gemini-4-carbon-001", 1_000_000, 100_000)])

    def send():
        a = next(answers)
        if isinstance(a, Exception):
            raise a
        return a

    with observe(checks.append, records.append):
        assert call("detect", "gemini-4-carbon", send, backoff=0).data == "ok"
    assert checks == ["detect", "detect"]
    assert [r["error"] for r in records] == ["Retryable", None]
    assert records[1]["cost_usd"] == pytest.approx(4 + 2)


def test_paid_but_unusable_reply_is_charged_then_raised():
    records = []
    cut = {
        "candidates": [{"content": {"parts": [{"text": '{"a": 1'}]}, "finishReason": "MAX_TOKENS"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 7},
    }
    with observe(None, records.append), pytest.raises(Truncated):
        call("detect", "gemini-4-carbon", lambda: _reply(cut, "gemini-4-carbon", "low"), retries=0)
    assert records[0]["output_tokens"] == 12 and records[0]["error"] == "Truncated"


def test_missing_key_and_budget_are_not_retried():
    calls = []

    def send():
        calls.append(1)
        raise MissingKey("키 없음")

    with pytest.raises(MissingKey):
        call("judge", "claude-opus-5-5", send)
    assert len(calls) == 1

    def broke(_):
        raise BudgetExceeded("끝")

    with observe(broke, None), pytest.raises(BudgetExceeded):
        call("judge", "claude-opus-5-5", send)
    assert len(calls) == 1


def test_unknown_model_is_priced_high_and_local_is_free():
    assert cost_usd("새-모델", 1_000_000, 0) == llm.FALLBACK_PRICE[0]
    assert cost_usd("local/exaone", 1_000_000, 1_000_000) == 0
