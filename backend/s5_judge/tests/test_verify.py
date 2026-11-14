from shared.schemas.candidates import Candidate, Candidates
from s5_judge.verify import is_hard_to_revert, verify


def _finding(**kw):
    base = dict(title="t", problem="p", explanation="e", risk_level="medium", confidence="high",
                candidate_ids=[], evidence_ids=[], suggestion="s")
    base.update(kw)
    return base


def _run(raw, tankday, channel="SNS", candidates=None):
    meta, cands, evid = tankday
    return verify(raw, channel, meta.upload_id, candidates or cands, evid, "claude-opus-5-5", "medium")


def test_valid_evidence_becomes_risk_candidate(tankday):
    v = _run({"findings": [_finding(evidence_ids=["case:starbucks-tankday-2026", "lex:탱크데이"])],
              "approver_summary": "s"}, tankday)
    assert v.overall == "위험 후보"
    assert v.findings[0].status == "위험 후보"
    ev = v.findings[0].evidence
    assert [e.id for e in ev] == ["case:starbucks-tankday-2026", "lex:탱크데이"]
    assert ev[0].title == "스타벅스코리아 '탱크데이' 텀블러 기획전 논란"
    assert ev[0].source.startswith("https://")
    assert ev[1].title == "탱크데이" and ev[1].source is None  # 표현 사전은 id에서 제목을 만든다


def test_invented_evidence_id_is_downgraded_to_review(tankday):
    v = _run({"findings": [_finding(evidence_ids=["case:made-up"])], "approver_summary": "s"}, tankday)
    assert v.overall == "추가 검토 필요"
    f = v.findings[0]
    assert f.status == "추가 검토 필요"
    assert f.evidence == []
    assert any("case:made-up" in n for n in f.notes)


def test_partially_invalid_evidence_keeps_valid_ones(tankday):
    v = _run({"findings": [_finding(evidence_ids=["lex:탱크데이", "nope"])], "approver_summary": "s"}, tankday)
    assert v.findings[0].status == "위험 후보"
    assert [e.id for e in v.findings[0].evidence] == ["lex:탱크데이"]


def test_no_findings_means_no_special_risk(tankday):
    v = _run({"findings": [], "approver_summary": "없음"}, tankday)
    assert v.overall == "특이 위험 미발견"
    assert v.findings == []


def test_hard_to_revert_channel_raises_risk(tankday):
    raw = {"findings": [_finding(risk_level="medium", evidence_ids=["lex:탱크데이"])], "approver_summary": "s"}
    assert _run(raw, tankday, channel="SNS").findings[0].risk_level == "medium"
    v = _run(raw, tankday, channel="옥외 현수막")
    assert v.findings[0].risk_level == "high"
    assert any("되돌리기 어려운" in n for n in v.findings[0].notes)


def test_channel_weight_not_applied_to_unverified_findings(tankday):
    raw = {"findings": [_finding(risk_level="low", evidence_ids=[])], "approver_summary": "s"}
    assert _run(raw, tankday, channel="방송").findings[0].risk_level == "low"


def test_unknown_candidate_dropped_and_bbox_attached(tankday):
    cands = Candidates(upload_id="x", items=[
        Candidate(id="c1", source="carbon", desc="깃발", bbox=[0.1, 0.1, 0.3, 0.4]),
    ])
    raw = {"findings": [_finding(candidate_ids=["c1", "c9"], evidence_ids=["lex:탱크데이"])], "approver_summary": "s"}
    f = _run(raw, tankday, candidates=cands).findings[0]
    assert f.candidate_ids == ["c1"]
    assert f.bboxes == [[0.1, 0.1, 0.3, 0.4]]
    assert any("c9" in n for n in f.notes)


def test_findings_sorted_risk_first(tankday):
    raw = {"findings": [
        _finding(title="review", risk_level="high", evidence_ids=[]),
        _finding(title="low", risk_level="low", evidence_ids=["lex:탱크데이"]),
        _finding(title="high", risk_level="high", evidence_ids=["lex:탱크데이"]),
    ], "approver_summary": "s"}
    v = _run(raw, tankday)
    assert [f.title for f in v.findings] == ["high", "low", "review"]
    assert [f.id for f in v.findings] == ["f1", "f2", "f3"]


def test_is_hard_to_revert():
    assert is_hard_to_revert("지하철 광고")
    assert is_hard_to_revert("tv")
    assert not is_hard_to_revert("인스타그램")
    assert not is_hard_to_revert(None)
