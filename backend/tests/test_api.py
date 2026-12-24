import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import Review
from app.seed import seed
from s1_input import files


def post(client, name="a.png", content=None, **form):
    if content is None:
        out = io.BytesIO()
        Image.new("RGB", (50, 50)).save(out, "PNG")
        content = out.getvalue()
    data = {"title": "제목", "requester": "김요청", **form}
    return client.post("/api/reviews", files={"file": (name, content)}, data=data)


@pytest.mark.parametrize(
    "kwargs,status",
    [
        ({"name": "a.gif"}, 415),
        ({"content": b""}, 422),
        ({"content": b"MZ not an image"}, 422),
        ({"name": "a.pdf"}, 422),  # 이름만 PDF인 PNG
        ({"post_date": "2027-02-30"}, 422),
        ({"channel": "아무채널"}, 422),
        ({"title": "  "}, 422),
        ({"target_country": "KOR"}, 422),
        ({"parent_id": "00000000-0000-0000-0000-000000000000"}, 404),
    ],
)
def test_bad_uploads_are_rejected_and_leave_no_files(client, settings, session, kwargs, status):
    assert post(client, **kwargs).status_code == status
    assert session.scalar(select(Review.id)) is None
    assert not [p for p in settings.storage_dir.rglob("*") if p.is_file()]


def test_size_limit(client, monkeypatch):
    monkeypatch.setattr(files, "MAX_UPLOAD_BYTES", 40)
    assert post(client).status_code == 413


def test_file_name_cannot_escape_storage(client, settings, session):
    assert post(client, name="../../../etc/x.png").status_code == 202
    assert session.scalar(select(Review.file_name)) == "x.png"
    [saved] = [p for p in settings.storage_dir.rglob("*") if p.is_file()]
    assert saved.name == "source.png"


def test_lists_and_pages(client, session, settings):
    seed(session, settings)
    todo = client.get("/api/reviews?view=todo").json()
    assert todo["counts"] == {"todo": 4, "working": 0, "done": 3}
    dates = [i["post_date"] for i in todo["items"]]
    assert dates == sorted(dates)  # 게시일이 가까운 것부터
    rid = next(i["id"] for i in todo["items"] if i["title"].startswith("로즈"))
    d = client.get(f"/api/reviews/{rid}").json()
    assert d["pages"] == 2
    assert client.get(f"/api/reviews/{rid}/pages/1?size=thumb").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/reviews/{rid}/pages/2").status_code == 404
    assert client.get(f"/api/reviews/{rid}/pages/-1").status_code == 404
    assert client.get("/api/reviews/00000000-0000-0000-0000-000000000000").status_code == 404


def test_demo_documents_say_what_is_real(client, session, settings):
    assert len(seed(session, settings)) == 7
    assert seed(session, settings) == []  # 두 번 넣어도 늘지 않는다
    by_key = {r.sample_key: r.id for r in session.scalars(select(Review))}

    def sources(key):
        d = client.get(f"/api/reviews/{by_key[key]}").json()
        return {s["key"]: s["source"] for s in d["stages"]}

    assert sources("tank-day")["detect"] == "recorded"
    assert sources("tank-day")["judge"] == "example"
    assert sources("serum")["detect"] == "example"
    assert set(sources("festival").values()) == {"live"}


def test_context_page_hides_the_slurs_themselves(client):
    body = client.get("/api/context")
    assert body.json()["lexicon_total"] == 34 and len(body.json()["cases"]) == 18
    for term in ("꼴페미", "짱깨", "틀딱", "기레기"):
        assert term not in body.text


def test_quick_check_without_models(client):
    found = client.post("/api/context/check", json={"text": "탱크데이 한정", "post_date": "2027-05-17"}).json()
    assert {"lex:탱크데이", "cal:05-18", "case:starbucks-tankday-2026"} == {e["id"] for e in found}
    assert client.post("/api/context/check", json={"text": "봄맞이 신상 20% 할인"}).json() == []


def test_status_and_ops_without_worker(client):
    assert client.get("/api/status").json() == dict.fromkeys(["worker", "detect", "judge", "regenerate", "ocr"], False)
    assert client.get("/api/ops").json()["spent_today_usd"] == 0
    assert client.get("/api/health").json() == {"status": "ok"}


def test_calendar_links_open_documents(client, session, settings):
    seed(session, settings)
    days = {d["name"]: d for d in client.get("/api/calendar").json()}
    assert [r["title"] for r in days["5·18 민주화운동 기념일"]["reviews"]] == ["5월 텀블러 할인 포스터"]
