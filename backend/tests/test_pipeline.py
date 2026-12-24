"""이어 하기, 실패 처리, 비용 상한. 모델 응답만 가짜로 바꾸고 전처리·검색·검증·DB는 실제로 돈다."""

import io
import threading

import pymupdf
import pytest
from PIL import Image
from sqlalchemy import select, text

from app import pipeline as pl
from app import queue, worker
from app.db import SessionLocal
from app.models import ApprovalEvent, Job, LlmCall, Review, ReviewStage
from s3_detect import detect as det
from s5_judge.clients.claude import ClaudeResult
from shared.llm import Reply, Retryable, call

FOUND = {
    "scene": "행사 포스터",
    "texts": [{"text": "5월 18일 탱크데이", "bbox": [60, 70, 120, 700]}],
    "candidates": [
        {
            "category": "text",
            "description": "위쪽에 크게 적힌 날짜와 행사 이름",
            "text": "5월 18일 탱크데이",
            "bbox": [60, 70, 120, 700],
            "small_detail": False,
            "certain": True,
            "search_hints": ["탱크"],
        }
    ],
}
EMPTY = {"scene": "하늘", "texts": [], "candidates": []}
FINDING = {
    "title": "5·18과 탱크",
    "problem": "p",
    "explanation": "e",
    "risk_level": "high",
    "confidence": "high",
    "candidate_ids": ["p0-c1"],
    "evidence_ids": ["lex:탱크데이", "cal:05-18"],
    "suggestion": "이름을 바꾸세요",
}


class Models:
    """가짜 Gemini와 Claude. 실제 호출처럼 shared.llm.call을 지난다."""

    def __init__(self):
        self.detect_calls = 0
        self.judge_calls = 0
        self.ocr_calls = 0
        self.detect = lambda n: FOUND
        self.judge = lambda: {"findings": [FINDING], "approver_summary": "날짜와 문구가 겹칩니다."}

    def gemini(self, prompt, images, schema, effort="low", stage="detect", **_):
        with threading.Lock():
            self.detect_calls += 1
            n = self.detect_calls

        def send():
            data = self.detect(n)
            if isinstance(data, Exception):
                raise data
            return Reply(data, "gemini-4-carbon", 1000, 100)

        reply = call(stage, "gemini-4-carbon", send, retries=0)
        return reply.data, {"model": reply.model, **reply.meta}

    def claude(self, system, content, schema):
        self.judge_calls += 1

        def send():
            data = self.judge()
            if isinstance(data, Exception):
                raise data
            return Reply(ClaudeResult(data, "claude-opus-5-5", "end_turn"), "claude-opus-5-5", 5000, 500)

        return call("judge", "claude-opus-5-5", send, retries=0).data


@pytest.fixture
def models(monkeypatch):
    m = Models()
    monkeypatch.setattr(det.gemini, "generate_json", m.gemini)
    monkeypatch.setattr("s5_judge.judge.ClaudeJudgeClient.complete", lambda self, *a: m.claude(*a))
    monkeypatch.setattr(pl, "find_spec", lambda name: True)

    def ocr(doc):
        m.ocr_calls += 1
        for p in doc["pages"]:
            p["ocr"] = {"full_text": "한정 수량", "blocks": []}
        return doc

    monkeypatch.setattr(pl, "run_document_ocr", ocr)
    return m


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (200, 260), "white").save(out, "PNG")
    return out.getvalue()


def pdf(pages: int) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page(width=200, height=260)
    return doc.tobytes()


def upload(client, content=None, name="poster.png", **form):
    form = {"title": "포스터", "requester": "김요청", "post_date": "2027-05-18", **form}
    r = client.post("/api/reviews", files={"file": (name, content or png())}, data=form)
    assert r.status_code == 202, r.text
    return r.json()["id"]


def drain(settings, limit=20):
    for _ in range(limit):
        if not worker.run_once(settings):
            return
    raise AssertionError("작업이 끝나지 않는다")


def stages(client, rid):
    return {s["key"]: s for s in client.get(f"/api/reviews/{rid}").json()["stages"]}


def test_whole_run_ends_in_approval_queue(client, settings, models, session):
    rid = upload(client, text="5월 한정 탱크데이", channel="현수막")
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert (d["status"], d["overall"], d["analysis_no"]) == ("pending", "위험 후보", 1)
    assert d["findings"][0]["locations"][0]["bbox"] == [60, 70, 120, 700]
    assert {e["id"] for e in d["evidence"] if e["cited"]} == {"lex:탱크데이", "cal:05-18"}
    assert d["ocr_texts"] == ["한정 수량", "5월 18일 탱크데이"]
    assert [e["action"] for e in d["events"]] == ["submitted", "analyzed"]
    assert all(s["status"] == "done" and s["source"] == "live" for s in d["stages"])
    assert client.get(f"/api/reviews/{rid}/pages/0").headers["content-type"] == "image/png"
    # 스레드에서 부른 탐지 두 번도 비용 기록에 남는다
    calls = session.execute(select(LlmCall.stage, LlmCall.input_tokens, LlmCall.review_id)).all()
    assert sorted(c.stage for c in calls) == ["detect", "detect", "judge"]
    assert all(str(c.review_id) == rid for c in calls)


def test_resumes_from_the_page_that_failed(client, settings, models):
    # 쪽마다 두 번(전체·한국 맥락) 부른다. 3쪽 문서의 2쪽에서 두 번 다 실패하면 2쪽부터 다시 한다.
    models.detect = lambda n: Retryable("HTTP 503") if n in (3, 4) else EMPTY
    rid = upload(client, pdf(3), "leaflet.pdf")
    assert worker.run_once(settings)
    s = stages(client, rid)
    assert (s["preprocess"]["status"], s["ocr"]["status"], s["detect"]["status"]) == ("done", "done", "waiting")
    assert client.get(f"/api/reviews/{rid}").json()["status"] == "analyzing"
    drain(settings)
    assert models.detect_calls == 2 + 2 + 4  # 1쪽, 실패한 2쪽, 다시 2·3쪽
    assert models.ocr_calls == 1
    assert stages(client, rid)["detect"]["attempts"] == 2


def test_judge_failure_does_not_repeat_detection(client, settings, models):
    answers = iter([Retryable("연결 끊김"), {"findings": [FINDING], "approver_summary": "요약"}])
    models.judge = lambda: next(answers)
    rid = upload(client)
    drain(settings)
    assert (models.detect_calls, models.judge_calls) == (2, 2)
    assert client.get(f"/api/reviews/{rid}").json()["overall"] == "위험 후보"


@pytest.mark.parametrize("broken", ["detect", "judge"])
def test_permanent_failure_never_becomes_no_risk(client, settings, models, broken):
    setattr(models, broken, (lambda n: Retryable("HTTP 503")) if broken == "detect" else (lambda: Retryable("끊김")))
    rid = upload(client)
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert (d["status"], d["overall"]) == ("pending", "추가 검토 필요")
    assert {s["key"]: s for s in d["stages"]}[broken]["status"] == "failed"
    assert d["notes"]
    # 고친 뒤 실패한 단계부터 다시 하면 정상 판결이 나온다
    models.detect, models.judge = lambda n: EMPTY, lambda: {"findings": [], "approver_summary": "없음"}
    r = client.post(f"/api/reviews/{rid}/rerun", json={"stage": broken, "actor": "이결재"})
    assert r.status_code == 202
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert (d["overall"], d["analysis_no"]) == ("특이 위험 미발견", 2)
    assert models.ocr_calls == 1
    assert [e["action"] for e in d["events"]] == ["submitted", "analyzed", "rerun_requested", "analyzed"]


def test_one_blind_detection_path_blocks_no_risk(client, settings, models):
    models.detect = lambda n: Retryable("HTTP 503") if n == 1 else EMPTY
    models.judge = lambda: {"findings": [], "approver_summary": "문제없음"}
    rid = upload(client, post_date="")
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["overall"] == "추가 검토 필요"
    assert stages(client, rid)["detect"]["status"] == "degraded"


def test_vector_search_failure_blocks_no_risk(client, settings, models, monkeypatch):
    def broken(_):
        raise OSError("모델을 내려받지 못함")

    monkeypatch.setattr(pl, "get_embedder", broken)
    models.judge = lambda: {"findings": [], "approver_summary": "문제없음"}
    rid = upload(client, text="탱크데이")
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["overall"] == "추가 검토 필요"
    assert "lex:탱크데이" in {e["id"] for e in d["evidence"]}  # 사전 검색은 계속된다
    assert stages(client, rid)["retrieve"]["attempts"] == settings.max_attempts


def test_unverified_citation_needs_a_person(client, settings, models):
    fake = {**FINDING, "evidence_ids": ["lex:탱크데이", "case:지어낸-사례"]}
    models.judge = lambda: {"findings": [fake], "approver_summary": "위험"}
    rid = upload(client, text="탱크데이")
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["overall"] == "추가 검토 필요"
    assert "지어낸-사례" in d["findings"][0]["notes"][0]


def test_without_keys_the_document_still_reaches_a_person(client, settings):
    rid = upload(client, text="탱크데이 텀블러")
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert (d["status"], d["overall"]) == ("pending", "추가 검토 필요")
    s = {s["key"]: s for s in d["stages"]}
    assert "GEMINI_API_KEY" in s["detect"]["error"] and s["detect"]["attempts"] == 1
    assert {"lex:탱크데이", "cal:05-18"} <= {e["id"] for e in d["evidence"]}


def test_budget_stops_calls_before_spending(client, settings, models, session):
    session.add(LlmCall(stage="detect", model="gemini-4-carbon", cost_usd=5))
    session.commit()
    rid = upload(client)
    drain(settings)
    assert session.scalar(select(LlmCall.id).where(LlmCall.review_id.is_not(None))) is None
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["overall"] == "추가 검토 필요" and "예산" in stages(client, rid)["detect"]["error"]


@pytest.mark.parametrize("name,content", [("a.png", png()[:60]), ("a.pdf", b"%PDF-1.7 broken")])
def test_unreadable_file_fails_with_a_reason(client, settings, name, content):
    rid = upload(client, content, name)
    drain(settings)
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["status"] == "failed" and d["overall"] is None
    assert "열지 못했어요" in d["events"][-1]["comment"]


def test_dead_worker_is_replaced_and_cannot_write_back(client, settings, models, session):
    rid = upload(client)
    dead = queue.claim_next(session, lease_seconds=settings.lease_seconds)
    assert not worker.run_once(settings)  # 아직 lease가 살아 있어 아무도 집지 못한다
    session.execute(text("UPDATE jobs SET lease_until = now() - interval '1 second'"))
    session.commit()
    drain(settings)
    assert client.get(f"/api/reviews/{rid}").json()["status"] == "pending"
    with pytest.raises(queue.LostLease):
        pl.Pipeline(dead, settings, SessionLocal)._update_stage("detect", detail="늦은 결과")


def test_two_workers_do_not_take_the_same_job(client, session):
    upload(client)
    first = session.scalars(select(Job).with_for_update()).one()  # 다른 워커가 집는 중이라 행이 잠겨 있다
    with SessionLocal() as other:
        other.execute(text("SET lock_timeout = '2s'"))
        assert queue.claim_next(other, 60) is None  # 기다리지도, 같이 집지도 않는다
    session.rollback()
    assert queue.claim_next(session, 60).id == first.id
    assert queue.claim_next(session, 60) is None


def test_stage_output_is_cleared_downstream_on_rerun(client, settings, models, session):
    rid = upload(client)
    drain(settings)
    client.post(f"/api/reviews/{rid}/rerun", json={"stage": "retrieve", "actor": "이결재"})
    rows = {s.key: s for s in session.scalars(select(ReviewStage).where(ReviewStage.review_id == rid))}
    assert rows["detect"].output and rows["retrieve"].output is None and rows["judge"].status == "pending"
    assert session.scalar(select(Review.status)) == "analyzing"
    assert client.post(f"/api/reviews/{rid}/rerun", json={"stage": "judge", "actor": "이결재"}).status_code == 409
    assert session.scalars(select(Job.status).order_by(Job.id)).all() == ["done", "queued"]


def test_analyzed_event_keeps_the_verdict(client, settings, models, session):
    upload(client)
    drain(settings)
    event = session.scalars(select(ApprovalEvent).where(ApprovalEvent.action == "analyzed")).one()
    assert event.snapshot["overall"] == "위험 후보"
