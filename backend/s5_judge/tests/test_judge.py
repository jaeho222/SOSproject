import json
from types import SimpleNamespace

import pytest

from s5_judge.clients.claude import ClaudeResult, _to_result
from s5_judge.inputs import InputFormatError, parse_candidates, parse_evidence
from s5_judge.judge import JUDGE_OUTPUT_SCHEMA, JudgeMeta, build_content, judge
from s5_judge.tests.conftest import FakeClient


def _ok(output, model="claude-opus-5-5"):
    return ClaudeResult(output=output, model=model, stop_reason="end_turn")


def test_normal_path_runs_verify(tankday):
    meta, cands, evid = tankday
    client = FakeClient(
        _ok(
            {
                "findings": [
                    {
                        "title": "5·18 게시일과 '탱크' 조합",
                        "problem": "p",
                        "explanation": "e",
                        "risk_level": "high",
                        "confidence": "high",
                        "candidate_ids": ["t1"],
                        "evidence_ids": ["lex:탱크데이"],
                        "suggestion": "다른 날짜로 게시",
                    }
                ],
                "approver_summary": "위험",
            }
        )
    )
    v = judge(meta, cands, evid, client=client)
    assert v.overall == "위험 후보"
    assert v.model == "claude-opus-5-5" and v.effort == "medium"
    assert v.findings[0].locations[0].candidate_id == "t1"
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


def test_client_exception_returns_review_verdict(tankday):
    """[리뷰 P2] 타임아웃·연결 실패가 예외로 터지지 않고 검토 필요로 돌아와야 한다."""
    meta, cands, evid = tankday
    v = judge(meta, cands, evid, client=FakeClient(raises=TimeoutError("read timed out")))
    assert v.overall == "추가 검토 필요"
    assert any("TimeoutError" in n for n in v.notes)


def test_bad_input_returns_review_verdict():
    meta = JudgeMeta(upload_id="x", image_paths=["없는_파일.png"])
    v = judge(meta, {"candidates": []}, {"evidence": []}, client=FakeClient(_ok({"findings": []})))
    assert v.overall == "추가 검토 필요"
    assert any("판결 호출 실패" in n for n in v.notes)


@pytest.mark.parametrize(
    "bad_evidence",
    [
        None,
        {"error": "retrieval unavailable"},
        {"lexicon_hits": [], "similar_cases": [], "similar_examples": []},  # /retrieve 응답을 잘못 넘긴 경우
        {"evidence": "nope"},
        {"evidence": [{"text": "id와 kind가 없음"}]},
        "문자열",
    ],
)
def test_broken_evidence_is_not_treated_as_no_evidence(tankday, bad_evidence):
    """[리뷰 2차 P2] 검색 실패·잘못된 응답이 '근거 0건 → 특이 위험 미발견'으로 끝나면 안 된다."""
    meta, cands, _ = tankday
    client = FakeClient(_ok({"findings": [], "approver_summary": "없음"}))
    v = judge(meta, cands, bad_evidence, client=client)
    assert v.overall == "추가 검토 필요"
    assert any("입력 형식 오류" in n for n in v.notes)
    assert client.calls == []  # 형식이 틀리면 모델을 부르지 않는다


def test_empty_evidence_is_still_valid(clean):
    meta, cands, evid = clean
    assert evid == {"evidence": [], "category_vote": {}}
    v = judge(meta, cands, evid, client=FakeClient(_ok({"findings": [], "approver_summary": "없음"})))
    assert v.overall == "특이 위험 미발견"


@pytest.mark.parametrize(
    "bad_candidates",
    [
        {"error": "detect failed"},
        {"request_id": "r"},  # 후보 목록 키 없음
        {"candidates": None},
        {"candidates": ["문자열 후보"]},
        # [리뷰 3차 P1] 항목 안의 형식 오류도 예외가 밖으로 나가면 안 된다
        {"candidates": [{"description": "깃발"}]},  # id 없음
        {"candidates": [{"id": "c1", "bbox": "0,0,1,1"}]},  # bbox 타입 오류
        {"candidates": [], "ocr_texts": 3},  # OCR 형식 오류
    ],
)
def test_broken_candidates_go_to_review(tankday, bad_candidates):
    meta, _, evid = tankday
    client = FakeClient(_ok({"findings": []}))
    v = judge(meta, bad_candidates, evid, client=client)  # 예외 없이 돌아와야 한다
    assert v.overall == "추가 검토 필요"
    assert any("입력 형식 오류" in n for n in v.notes)
    assert client.calls == []


def test_ocr_text_string_is_not_split_into_characters():
    """[리뷰 3차 P2] 문자열 OCR이 글자 단위로 쪼개지면 '홍어' 같은 표현을 놓친다."""
    assert parse_candidates({"candidates": [], "ocr_texts": "홍어 특가"}).ocr_texts == ["홍어 특가"]
    assert parse_candidates({"candidates": [], "ocr_text": "홍어 특가"}).ocr_texts == ["홍어 특가"]
    assert parse_candidates({"candidates": [], "ocr_texts": ["a", "b"]}).ocr_texts == ["a", "b"]
    assert parse_candidates({"candidates": []}).ocr_texts == []


def test_null_error_key_is_not_an_error(tankday):
    """[리뷰 3차 P3] "error": null 은 정상 응답."""
    meta, cands, evid = tankday
    v = judge(
        meta,
        {**cands, "error": None},
        {**evid, "error": None},
        client=FakeClient(_ok({"findings": [], "approver_summary": "없음"})),
    )
    assert v.overall == "특이 위험 미발견"


def test_image_material_without_detect_result_goes_to_review(tankday, tmp_path):
    """[리뷰 3차 P3] 이미지 자료인데 ③ 결과가 None이면 탐지 실패일 수 있다."""
    meta, _, evid = tankday
    img = tmp_path / "page0.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    meta.image_paths = [str(img)]
    client = FakeClient(_ok({"findings": []}))
    v = judge(meta, None, evid, client=client)
    assert v.overall == "추가 검토 필요"
    assert any("③ 탐지 결과가 없음" in n for n in v.notes)
    assert client.calls == []


def test_no_detect_stage_means_zero_candidates():
    """문구만 있는 자료는 ③을 거치지 않으므로 None을 후보 0개로 받는다."""
    assert parse_candidates(None).candidates == []
    with pytest.raises(InputFormatError):
        parse_evidence(None)


def test_failure_records_actual_model(tankday):
    """[리뷰 P3] fallback 모델이 응답한 뒤 실패하면 실제 모델이 기록돼야 한다."""
    meta, cands, evid = tankday
    v = judge(meta, cands, evid, client=FakeClient(ClaudeResult(None, "claude-opus-4-8", "max_tokens")))
    assert v.model == "claude-opus-4-8"


def test_accepts_detect_and_retrieve_field_names(tankday):
    """③(description/sources)와 ④식(desc/source/items) 이름을 모두 받는다."""
    a = parse_candidates({"request_id": "r", "candidates": [{"id": "c1", "description": "x", "sources": ["carbon"]}]})
    b = parse_candidates({"upload_id": "r", "items": [{"id": "c1", "desc": "x", "source": "carbon"}]})
    assert a.candidates[0].model_dump() == b.candidates[0].model_dump()
    assert a.request_id == b.request_id == "r"


def test_content_carries_date_text_and_evidence_ids(tankday):
    meta, cands, evid = tankday
    text = build_content(meta, parse_candidates(cands), parse_evidence(evid))[-1]["text"]
    assert "2026-05-18" in text
    assert "탱크데이" in text
    for e in evid["evidence"]:
        assert e["id"] in text


def test_search_hints_not_sent_to_judge(tankday):
    """[PR #5 승인 리뷰] ③의 search_hints는 ④ 검색용이라 판결 프롬프트에 들어가면 안 된다."""
    meta, _, evid = tankday
    cands = parse_candidates(
        {
            "candidates": [
                {
                    "id": "c1",
                    "category": "상징",
                    "description": "녹색 차량 형태 그림",
                    "sources": ["carbon"],
                    "small_detail": True,
                    "certain": False,
                    "zoom_note": "확대해 보니 포신 모양은 없음",
                    "search_hints": ["광주민주화운동", "탱크데이"],
                    "internal_score": 0.3,
                }
            ]
        }
    )
    text = build_content(JudgeMeta(upload_id="x"), cands, parse_evidence(evid))[-1]["text"]
    cand_block = json.loads(text.split("<탐지_후보>")[1].split("</탐지_후보>")[0])[0]
    # ③의 관찰 필드는 들어간다
    assert cand_block["zoom_note"] == "확대해 보니 포신 모양은 없음"
    assert cand_block["certain"] is False
    assert cand_block["small_detail"] is True and cand_block["category"] == "상징"
    # 검색용 힌트와 목록에 없는 필드는 빠진다
    assert "search_hints" not in cand_block and "internal_score" not in cand_block
    assert "광주민주화운동" not in json.dumps(cand_block, ensure_ascii=False)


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
    return SimpleNamespace(
        content=blocks,
        stop_reason=stop_reason,
        model=model,
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        stop_details=None,
    )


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


def test_to_result_unparseable_json_is_not_an_exception():
    """[리뷰 P2] JSON 해석 실패도 예외 대신 실패 결과로."""
    r = _to_result(_resp([SimpleNamespace(type="text", text="{깨진 json")]))
    assert r.output is None and r.stop_reason == "parse_error"


def test_to_result_refusal():
    resp = _resp([], stop_reason="refusal")
    resp.stop_details = SimpleNamespace(category="bio")
    r = _to_result(resp)
    assert r.output is None and r.refusal_category == "bio"
