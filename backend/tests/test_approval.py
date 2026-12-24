"""⑥ 결재와 ⑦ 재생성"""

import threading

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import worker
from app.db import SessionLocal
from app.models import ApprovalEvent, Regeneration, Review, Worker
from app.seed import REQUESTER, seed
from s6_approval.service import DecisionError, decide


@pytest.fixture
def docs(session, settings, client):
    seed(session, settings)
    return {r.sample_key: r for r in session.scalars(select(Review))}


def decision(client, review, action="approved", reviewer="이결재", comment="", analysis_no=None):
    body = {
        "action": action,
        "reviewer": reviewer,
        "comment": comment,
        "analysis_no": analysis_no or review.analysis_no,
    }
    return client.post(f"/api/reviews/{review.id}/decision", json=body)


def test_decision_records_who_when_why_and_what(client, docs, session):
    r = decision(client, docs["tank-day"], "revision_requested", comment="날짜와 문구를 바꿔 주세요.")
    assert r.status_code == 200 and r.json()["status"] == "revision_requested"
    event = session.scalars(select(ApprovalEvent).order_by(ApprovalEvent.id.desc())).first()
    assert (event.actor, event.comment) == ("이결재", "날짜와 문구를 바꿔 주세요.")
    assert event.created_at and event.snapshot["findings"][0]["evidence"]


@pytest.mark.parametrize(
    "kwargs,status",
    [
        ({"action": "rejected"}, 422),
        ({"action": "revision_requested", "comment": "  "}, 422),
        ({"reviewer": " "}, 422),
        ({"reviewer": REQUESTER, "comment": "괜찮음"}, 422),  # 올린 사람이 스스로 승인
        ({}, 422),  # 위험 후보를 이유 없이 승인
        ({"comment": "확인함", "analysis_no": 99}, 409),  # 보던 판결이 바뀜
        ({"comment": "행사 취지 확인"}, 200),
    ],
)
def test_decision_rules(client, docs, kwargs, status):
    assert decision(client, docs["tank-day"], **kwargs).status_code == status


def test_no_risk_can_be_approved_without_a_reason(client, docs):
    assert decision(client, docs["sea-map-2"]).status_code == 200


def test_second_decision_is_409(client, docs):
    assert decision(client, docs["sea-map-2"]).status_code == 200
    assert decision(client, docs["sea-map-2"], "rejected", comment="늦음").status_code == 409


def test_simultaneous_decisions_only_one_wins(docs, session):
    results = []

    def act(name):
        with SessionLocal() as s:
            try:
                decide(s, docs["sea-map-2"].id, "approved", name, "", 1)
                results.append("ok")
            except DecisionError as e:
                results.append(e.status)

    threads = [threading.Thread(target=act, args=(n,)) for n in ("가", "나", "다")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results, key=str) == [409, 409, "ok"]
    n = select(ApprovalEvent).where(ApprovalEvent.review_id == docs["sea-map-2"].id, ApprovalEvent.action == "approved")
    assert len(session.scalars(n).all()) == 1


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE approval_events SET comment = '고침'",
        "DELETE FROM approval_events",
        "TRUNCATE approval_events",
        "DELETE FROM reviews WHERE sample_key = 'tumbler'",
    ],
)
def test_history_is_append_only(docs, session, sql):
    with pytest.raises(DBAPIError):
        session.execute(text(sql))
    session.rollback()


def test_resubmission_links_versions(client, docs):
    old = docs["tank-day"]
    files = {"file": ("v2.png", open("samples/tumbler.png", "rb"))}
    form = {"title": "포스터", "requester": "김요청", "parent_id": str(old.id)}
    assert client.post("/api/reviews", files=files, data=form).status_code == 409  # 아직 수정 요청을 받지 않음
    decision(client, old, "revision_requested", comment="고쳐 주세요")
    new = client.post("/api/reviews", files=files, data=form)
    assert new.status_code == 202
    d = client.get(f"/api/reviews/{new.json()['id']}").json()
    assert d["revision"] == 2 and [v["revision"] for v in d["versions"]] == [1, 2]
    assert d["events"][0]["action"] == "resubmitted"
    assert client.post("/api/reviews", files=files, data=form).status_code == 409  # 다음 판은 하나뿐


def test_regeneration_flow(client, docs, session, settings, monkeypatch):
    rid = docs["tank-day"].id
    body = {"actor": "이결재"}
    assert client.post(f"/api/reviews/{rid}/regenerations", json=body).status_code == 503  # 키를 가진 워커가 없음
    session.add(Worker(id="w", capabilities={"regenerate": True}))
    session.commit()
    assert client.post(f"/api/reviews/{docs['tumbler'].id}/regenerations", json=body).status_code == 422  # 제안 없음
    assert client.post(f"/api/reviews/{docs['serum'].id}/regenerations", json=body).status_code == 422  # 여러 쪽

    image = open("samples/tumbler.png", "rb").read()
    monkeypatch.setattr(worker, "generate", lambda src, fixes: (image, {"model": "fake", "fixes": len(fixes)}))
    made = client.post(f"/api/reviews/{rid}/regenerations", json=body)
    assert made.status_code == 202
    assert client.post(f"/api/reviews/{rid}/regenerations", json=body).status_code == 409  # 만드는 중
    assert worker.run_once(settings)
    gid = made.json()["id"]
    assert session.get(Regeneration, gid).info["fixes"] == 3
    assert client.get(f"/api/regenerations/{gid}/image").content == image

    # 만든 이미지를 다음 판으로 올리려면 먼저 수정 요청이 있어야 한다
    assert client.post(f"/api/regenerations/{gid}/review", json={"actor": "김요청"}).status_code == 409
    decision(client, docs["tank-day"], "revision_requested", comment="수정안으로 다시 올려 주세요")
    again = client.post(f"/api/regenerations/{gid}/review", json={"actor": "김요청"})
    assert again.status_code == 202
    assert client.get(f"/api/reviews/{again.json()['id']}").json()["revision"] == 2


def test_failed_regeneration_is_shown_and_does_not_count(client, docs, session, settings):
    session.add(Worker(id="w", capabilities={"regenerate": True}))
    session.commit()
    rid = docs["tank-day"].id
    client.post(f"/api/reviews/{rid}/regenerations", json={"actor": "이결재"})
    assert worker.run_once(settings)  # 실제로는 키가 없어 실패한다
    [r] = client.get(f"/api/reviews/{rid}").json()["regenerations"]
    assert r["status"] == "failed" and "OPENAI_API_KEY" in r["error"]
