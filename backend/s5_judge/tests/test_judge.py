import json
from types import SimpleNamespace

from s5_judge.clients.claude import ClaudeResult, _to_result
from s5_judge.judge import JUDGE_OUTPUT_SCHEMA, build_content, judge

from .conftest import FakeClient


def _ok(output):
    return ClaudeResult(output=output, model="claude-opus-5-5", stop_reason="end_turn")


def test_normal_path_runs_verify(tankday):
    meta, cands, evid = tankday
    client = FakeClient(_ok({
        "findings": [{
            "title": "5·18 게시일과 '탱크' 조합", "problem": "p", "explanation": "e",
            "risk_level": "high", "confidence": "high", "candidate_ids": ["t1"],
            "evidence_ids": ["lex:탱크데이"], "suggestion": "다른 날짜로 게시",
        }],
        "approver_summary": "위험",
    }))
    v = judge(meta, cands, evid, client=client)
    assert v.overall == "위험 후보"
    assert v.model == "claude-opus-5-5" and v.effort == "medium"
    assert len(client.calls) == 1


def test_refusal_never_passes_as_clean(tankday):
    meta, cands, evid = tankday
    client = FakeClient(ClaudeResult(None, "claude-opus-5-5", "refusal", refusal_category="general_harms"))
    v = judge(meta, cands, evid, client=client)
    assert v.overall == "추가 검토 필요"
    assert v.refused and v.refusal_category == "general_harms"


def test_truncated_output_goes_to_review(tankday):
    meta, cands, evid = tankday
    v = judge(meta, cands, evid, client=FakeClient(ClaudeResult(None, "claude-opus-5-5", "max_tokens")))
    assert v.overall == "추가 검토 필요"
    assert not v.refused


def test_content_carries_date_text_and_evidence_ids(tankday):
    meta, cands, evid = tankday
    text = build_content(meta, cands, evid)[-1]["text"]
    assert "2026-05-18" in text
    assert "탱크데이" in text
    for e in evid.evidence:
        assert e.id in text


def test_schema_is_strict():
    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for v in node.values():
                walk(v)
    walk(JUDGE_OUTPUT_SCHEMA)


def _resp(blocks, stop_reason="end_turn", model="claude-opus-5-5"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason, model=model,
                           usage=SimpleNamespace(input_tokens=10, output_tokens=5), stop_details=None)


def test_to_result_joins_split_text_after_fallback():
    payload = json.dumps({"findings": [], "approver_summary": "ok"})
    blocks = [
        SimpleNamespace(type="text", text=payload[:20]),
        SimpleNamespace(type="fallback"),
        SimpleNamespace(type="text", text=payload[20:]),
    ]
    r = _to_result(_resp(blocks, model="claude-opus-4-8"))
    assert r.output == {"findings": [], "approver_summary": "ok"}
    assert r.fallback_used and r.model == "claude-opus-4-8"


def test_to_result_refusal():
    resp = _resp([], stop_reason="refusal")
    resp.stop_details = SimpleNamespace(category="bio")
    r = _to_result(resp)
    assert r.output is None and r.refusal_category == "bio"
