from s5_judge.inputs import parse_candidates
from s5_judge.verify import is_hard_to_revert, verify


def _finding(**kw):
    base = dict(
        title="t",
        problem="p",
        explanation="e",
        risk_level="medium",
        confidence="high",
        candidate_ids=[],
        evidence_ids=[],
        suggestion="s",
    )
    base.update(kw)
    return base


def _run(raw, parsed, channel="SNS", candidates=None):
    meta, cands, evid = parsed
    return verify(raw, channel, meta.upload_id, candidates or cands, evid, "claude-opus-5-5", "medium")


def test_valid_evidence_becomes_risk_candidate(parsed_tankday):
    v = _run(
        {
            "findings": [_finding(evidence_ids=["case:starbucks-tankday-2026", "lex:탱크데이"])],
            "approver_summary": "위험",
        },
        parsed_tankday,
    )
    assert v.overall == "위험 후보"
    assert v.approver_summary == "위험"
    ev = v.findings[0].evidence
    assert [e.id for e in ev] == ["case:starbucks-tankday-2026", "lex:탱크데이"]
    assert ev[0].title == "스타벅스코리아 '탱크데이' 텀블러 기획전 논란"
    assert ev[0].source.startswith("https://")
    assert ev[1].title == "탱크데이" and ev[1].source is None  # 표현 사전은 id에서 제목을 만든다


def test_invented_evidence_id_is_downgraded_to_review(parsed_tankday):
    v = _run({"findings": [_finding(evidence_ids=["case:made-up"])], "approver_summary": "s"}, parsed_tankday)
    assert v.overall == "추가 검토 필요"
    f = v.findings[0]
    assert f.status == "추가 검토 필요"
    assert f.evidence == []
    assert any("case:made-up" in n for n in f.notes)


def test_mixed_real_and_invented_evidence_goes_to_review(parsed_tankday):
    """[리뷰 P1] 진짜 근거와 가짜 근거를 섞어 인용하면 검증을 통과하면 안 된다."""
    v = _run({"findings": [_finding(evidence_ids=["lex:탱크데이", "nope"])], "approver_summary": "s"}, parsed_tankday)
    f = v.findings[0]
    assert f.status == "추가 검토 필요"
    assert v.overall == "추가 검토 필요"
    assert [e.id for e in f.evidence] == ["lex:탱크데이"]  # 확인된 근거는 참고로 남긴다
    assert any("nope" in n for n in f.notes)


def test_no_findings_means_no_special_risk(parsed_tankday):
    v = _run({"findings": [], "approver_summary": "없음"}, parsed_tankday)
    assert v.overall == "특이 위험 미발견"
    assert v.findings == []
    assert v.approver_summary == "없음"


def test_summary_rewritten_when_all_findings_fail_verification(parsed_tankday):
    """[리뷰 P2] 검증으로 판정이 내려가면 모델의 단정적 요약이 남으면 안 된다."""
    raw = {"findings": [_finding(evidence_ids=["fake:1"])], "approver_summary": "위험 확인, 게시 전 수정 필요"}
    v = _run(raw, parsed_tankday)
    assert v.overall == "추가 검토 필요"
    assert "위험 확인" not in v.approver_summary
    assert "확인되지 않았습니다" in v.approver_summary
    assert any("위험 확인, 게시 전 수정 필요" in n for n in v.notes)  # 원래 요약은 기록으로 남김


def test_summary_mentions_partial_downgrade(parsed_tankday):
    raw = {
        "findings": [
            _finding(title="ok", evidence_ids=["lex:탱크데이"]),
            _finding(title="bad", evidence_ids=["fake:1"]),
        ],
        "approver_summary": "위험 2건",
    }
    v = _run(raw, parsed_tankday)
    assert v.overall == "위험 후보"
    assert v.approver_summary.startswith("위험 2건")
    assert "1건은 근거를 확인하지 못해" in v.approver_summary


def test_hard_to_revert_channel_raises_risk(parsed_tankday):
    raw = {"findings": [_finding(risk_level="medium", evidence_ids=["lex:탱크데이"])], "approver_summary": "s"}
    assert _run(raw, parsed_tankday, channel="SNS").findings[0].risk_level == "medium"
    v = _run(raw, parsed_tankday, channel="현수막")
    assert v.findings[0].risk_level == "high"
    assert any("되돌리기 어려운" in n for n in v.findings[0].notes)


def test_channel_weight_not_applied_to_unverified_findings(parsed_tankday):
    raw = {"findings": [_finding(risk_level="low", evidence_ids=[])], "approver_summary": "s"}
    assert _run(raw, parsed_tankday, channel="TV").findings[0].risk_level == "low"


def test_channel_requires_exact_match():
    """[리뷰 P3] 부분 일치로 엉뚱한 채널이 잡히면 안 된다."""
    for ch in ["현수막", "TV", " 라디오 "]:
        assert is_hard_to_revert(ch), ch
    for ch in ["버스킹 공연", "유튜브 라이브방송", "인스타그램 TV", "포장마차 이벤트", "SNS", None, ""]:
        assert not is_hard_to_revert(ch), ch


def test_unknown_channel_is_noted(parsed_tankday):
    v = _run({"findings": [], "approver_summary": "s"}, parsed_tankday, channel="버스킹 공연")
    assert any("정해진 선택지에 없어" in n for n in v.notes)


def test_locations_keep_page_and_candidates_without_bbox(parsed_tankday):
    """[리뷰 P2] 여러 페이지 자료에서 페이지 번호가 위치에 남아야 한다."""
    cands = parse_candidates(
        {
            "candidates": [
                {"id": "c1", "description": "깃발", "sources": ["carbon"], "page": 2, "bbox": [100, 200, 400, 600]},
                {"id": "c2", "description": "글자", "sources": ["ocr"], "page": 3},
            ]
        }
    )
    raw = {
        "findings": [_finding(candidate_ids=["c1", "c2", "c9"], evidence_ids=["lex:탱크데이"])],
        "approver_summary": "s",
    }
    f = _run(raw, parsed_tankday, candidates=cands).findings[0]
    assert f.candidate_ids == ["c1", "c2"]
    assert [(loc.candidate_id, loc.page, loc.bbox) for loc in f.locations] == [
        ("c1", 2, [100, 200, 400, 600]),
        ("c2", 3, None),
    ]
    assert any("c9" in n for n in f.notes)


def test_duplicate_candidate_ids_removed(parsed_tankday):
    """[리뷰 P3] 같은 후보가 여러 번 들어가면 안 된다."""
    raw = {
        "findings": [_finding(candidate_ids=["t1", "t2", "t1"], evidence_ids=["lex:탱크데이"])],
        "approver_summary": "s",
    }
    f = _run(raw, parsed_tankday).findings[0]
    assert f.candidate_ids == ["t1", "t2"]
    assert len(f.locations) == 2


def test_findings_sorted_risk_first(parsed_tankday):
    raw = {
        "findings": [
            _finding(title="review", risk_level="high", evidence_ids=[]),
            _finding(title="low", risk_level="low", evidence_ids=["lex:탱크데이"]),
            _finding(title="high", risk_level="high", evidence_ids=["lex:탱크데이"]),
        ],
        "approver_summary": "s",
    }
    v = _run(raw, parsed_tankday)
    assert [f.title for f in v.findings] == ["high", "low", "review"]
    assert [f.id for f in v.findings] == ["f1", "f2", "f3"]
