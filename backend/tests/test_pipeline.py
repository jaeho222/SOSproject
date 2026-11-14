"""②~⑤ 연결(pipeline.run)과 POST /analyze 오프라인 테스트 — 모델·OCR·검색 호출은 가짜로 바꾼다.

저장소 루트에서: python -m pytest backend/tests
"""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import pipeline
from backend.s1_input import analyze as analyze_mod
from backend.s1_input import api as upload_api
from backend.s1_input.server import app
from s3_detect.detect import DetectError
from shared.schemas.candidates import Candidate, Candidates, Category, PageScene, Source
from shared.schemas.verdict import Verdict


def _doc(tmp_path, pages=1):
    out = []
    for i in range(1, pages + 1):
        p = tmp_path / f"page_{i}.png"
        Image.new("RGB", (40, 30), "white").save(p)
        out.append({"page_number": i, "original_image": str(p), "model_image": str(p),
                    "original_size": [40, 30], "model_size": [40, 30], "ocr": None})
    return {"document_id": "doc_test", "pages": out}


def _cands(doc_id="doc_test"):
    return Candidates(request_id=doc_id, pages=[PageScene(scene="테스트 장면")],
                      candidates=[Candidate(id="p0-c1", category=list(Category)[0], description="붉은 원",
                                            text="5/18", bbox=[0, 0, 100, 100], sources=[Source.carbon],
                                            search_hints=["욱일기"])],
                      ocr_texts=["모델이 읽은 글자"])


def _verdict(upload_id="doc_test", overall="위험 후보"):
    return Verdict(upload_id=upload_id, overall=overall, approver_summary="요약", model="fake", effort="low")


@pytest.fixture
def calls(monkeypatch):
    """③ ④ ⑤ 와 OCR 을 가짜로 바꾸고, 받은 인자를 기록한다."""
    rec = {}

    def detect(doc, **kw):
        rec["detect_doc"] = doc
        return _cands(doc["document_id"]), [{"step": "general"}]

    def retrieve(payload):
        rec["retrieve"] = payload
        return {"evidence": [{"id": "db:case:0", "kind": "case"}], "category_vote": {}}

    def judge(meta, candidates, evidence, client=None):
        rec["judge"] = (meta, candidates, evidence)
        return _verdict(meta.upload_id)

    monkeypatch.setattr(pipeline, "detect_document", detect)
    monkeypatch.setattr(pipeline, "retrieve", retrieve)
    monkeypatch.setattr(pipeline, "judge", judge)
    monkeypatch.setattr(pipeline, "_ocr", lambda doc: ["OCR 줄", "모델이 읽은 글자"])
    return rec


def test_run_passes_each_stage_output_to_the_next(tmp_path, calls):
    res = pipeline.run(preprocessed=_doc(tmp_path, pages=2), text="문구", post_date="2026-05-18",
                       channel="SNS", log_fn=lambda *a: None)

    assert set(res) >= {"document_id", "candidates", "evidence", "verdict", "timings", "warnings"}
    assert res["warnings"] == []
    # OCR 줄이 앞에 오고, 같은 글자는 한 번만
    assert res["candidates"]["ocr_texts"] == ["OCR 줄", "모델이 읽은 글자"]
    # ④ 는 ③ 후보와 게시 정보를 받는다
    p = calls["retrieve"]
    assert [c["id"] for c in p["candidates"]] == ["p0-c1"]
    assert p["text"] == "문구" and p["date"] == "2026-05-18" and p["country"] == "KR"
    # ⑤ 는 쪽 순서대로 축소본 경로와 ④ 출력을 받는다
    meta, cands, evid = calls["judge"]
    assert meta.upload_id == "doc_test" and meta.channel == "SNS"
    assert meta.image_paths == [pg["model_image"] for pg in _doc(tmp_path, pages=2)["pages"]]
    assert evid["evidence"][0]["id"] == "db:case:0"
    assert res["verdict"]["overall"] == "위험 후보"
    assert {"preprocess", "detect", "retrieve", "judge", "total"} <= set(res["timings"])


def test_detect_failure_goes_to_judge_without_candidates(tmp_path, calls, monkeypatch):
    def boom(doc, **kw):
        raise DetectError("0쪽 탐지 실패 — 전체 점검: 타임아웃")
    monkeypatch.setattr(pipeline, "detect_document", boom)

    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)

    assert res["candidates"] is None
    assert calls["judge"][1] is None          # ⑤ 가 '추가 검토 필요'로 막을 수 있게 None 그대로
    assert calls["retrieve"]["ocr_texts"] == ["OCR 줄", "모델이 읽은 글자"]   # OCR 글자로는 검색
    assert any(w.startswith("③ 탐지 실패") for w in res["warnings"])


def test_unexpected_detect_error_is_not_raised(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(pipeline, "detect_document", lambda doc, **kw: 1 / 0)
    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)
    assert res["candidates"] is None
    assert any("ZeroDivisionError" in w for w in res["warnings"])


def test_ocr_failure_keeps_model_text(tmp_path, calls, monkeypatch):
    def boom(doc):
        raise ImportError("paddleocr 없음")
    monkeypatch.setattr(pipeline, "_ocr", boom)

    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)

    assert res["candidates"]["ocr_texts"] == ["모델이 읽은 글자"]
    assert any(w.startswith("② OCR 실패") for w in res["warnings"])


def test_ocr_off_skips_ocr(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(pipeline, "_ocr", lambda doc: pytest.fail("OCR 이 불리면 안 됨"))
    pipeline.run(preprocessed=_doc(tmp_path), ocr=False, log_fn=lambda *a: None)


def test_retrieve_warnings_are_surfaced(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(pipeline, "retrieve",
                        lambda payload: {"evidence": [], "category_vote": {}, "warnings": ["검색 인덱스 로드 실패"]})
    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)
    assert "④ 검색 인덱스 로드 실패" in res["warnings"]


# ---------------------------------------------------------------- POST /analyze

@pytest.fixture
def client(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(upload_api, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(upload_api, "preprocess", lambda path, output_root=None: _doc(tmp_path))
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    return TestClient(app)


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "white").save(buf, "PNG")
    return buf.getvalue()


def test_analyze_returns_verdict_and_stage_outputs(client, calls):
    r = client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")},
                    data={"post_date": "2026-05-18", "text": "문구"})

    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"document_id", "candidates", "evidence", "verdict", "timings", "warnings", "approval_id"}
    Verdict(**body["verdict"])                     # ⑥ 이 받는 형식 그대로
    assert body["candidates"]["candidates"][0]["bbox"] == [0, 0, 100, 100]
    assert calls["retrieve"]["date"] == "2026-05-18" and calls["retrieve"]["text"] == "문구"
    # 결재 키가 없으면 등록은 건너뛰고 이유를 남긴다
    assert body["approval_id"] is None
    assert any("SUPABASE_SECRET_KEY" in w for w in body["warnings"])


def test_analyze_empty_form_fields_become_none(client, calls):
    r = client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")},
                    data={"post_date": "", "text": "", "target_country": ""})
    assert r.status_code == 200
    assert calls["retrieve"]["date"] is None and calls["retrieve"]["text"] is None
    assert calls["retrieve"]["country"] == "KR"


def test_analyze_rejects_unsupported_file(client, calls):
    r = client.post("/analyze", files={"file": ("a.json", b"{}", "application/json")})
    assert r.status_code == 400
    assert "judge" not in calls


def test_analyze_registers_approval_when_key_set(client, monkeypatch):
    import backend.s6_approval.db as db

    seen = {}

    def create(verdict):
        seen["verdict"] = verdict
        return {"id": "11111111-1111-1111-1111-111111111111"}

    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    monkeypatch.setattr(db, "create_approval", create)

    r = client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")})

    assert r.json()["approval_id"] == "11111111-1111-1111-1111-111111111111"
    # 응답 전체가 아니라 verdict 만 등록 (⑥ 은 backend.shared 경로로 import 하므로 이름·필드로 확인)
    assert type(seen["verdict"]).__name__ == "Verdict" and seen["verdict"].upload_id == "doc_test"


def test_analyze_approval_failure_keeps_verdict(client, monkeypatch):
    import backend.s6_approval.db as db

    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    monkeypatch.setattr(db, "create_approval", lambda v: (_ for _ in ()).throw(RuntimeError("DB 연결 실패")))

    body = client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")}).json()

    assert body["approval_id"] is None and body["verdict"]["overall"] == "위험 후보"
    assert any(w.startswith("⑥ 결재 등록 실패") for w in body["warnings"])


def test_approval_routes_are_mounted():
    paths = set(TestClient(app).get("/openapi.json").json()["paths"])
    assert {"/upload", "/analyze", "/health", "/api/approvals", "/api/approvals/{approval_id}"} <= paths


# ---------------------------------------------------------------- 보지 못한 부분이 있을 때 '미발견'으로 끝내지 않기

def _no_risk_judge(meta, candidates, evidence, client=None):
    return _verdict(meta.upload_id, overall="특이 위험 미발견")


def test_retrieve_failure_blocks_no_risk_verdict(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(pipeline, "retrieve", lambda p: {"evidence": [], "category_vote": {},
                                                         "warnings": ["검색 인덱스 로드 실패: FileNotFoundError"]})
    monkeypatch.setattr(pipeline, "judge", _no_risk_judge)

    v = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)["verdict"]

    assert v["overall"] == "추가 검토 필요"
    assert any("검색 인덱스 로드 실패" in n for n in v["notes"])     # ⑥ 스냅샷에도 남는다


def test_supabase_fallback_alone_keeps_verdict(tmp_path, calls, monkeypatch):
    """Supabase 반영만 실패하면 로컬 항목으로 검색은 했으므로 판정을 바꾸지 않는다."""
    monkeypatch.setattr(pipeline, "retrieve", lambda p: {"evidence": [], "category_vote": {},
                                                         "warnings": ["Supabase 반영 실패, 로컬 항목으로 진행: X"]})
    monkeypatch.setattr(pipeline, "judge", _no_risk_judge)

    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)

    assert res["verdict"]["overall"] == "특이 위험 미발견"
    assert res["warnings"] == ["④ Supabase 반영 실패, 로컬 항목으로 진행: X"]


def test_partial_detect_failure_is_surfaced_and_blocks_no_risk(tmp_path, calls, monkeypatch):
    """전체 점검이 타임아웃, 한국 특화만 성공(후보 0개) — 오류가 trace 에만 있으면 응답에서 사라진다."""
    def detect(doc, **kw):
        c = _cands()
        c.candidates = []
        return c, [{"step": "general", "error": "ReadTimeout"}, {"step": "korea:carbon_korea", "elapsed": 20}]
    monkeypatch.setattr(pipeline, "detect_document", detect)
    monkeypatch.setattr(pipeline, "judge", _no_risk_judge)

    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)

    assert res["verdict"]["overall"] == "추가 검토 필요"
    assert "③ general 경로 실패: ReadTimeout" in res["warnings"]


def test_zoom_failure_does_not_change_verdict(tmp_path, calls, monkeypatch):
    def detect(doc, **kw):
        return _cands(), [{"step": "general"}, {"step": "zoom:p0-c1", "error": "ReadTimeout"}]
    monkeypatch.setattr(pipeline, "detect_document", detect)
    monkeypatch.setattr(pipeline, "judge", _no_risk_judge)

    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None)

    assert res["verdict"]["overall"] == "특이 위험 미발견" and res["warnings"] == []


def test_detect_failure_with_real_judge_needs_review(tmp_path, calls, monkeypatch):
    """⑤ 는 진짜 judge 를 쓴다. 이미지 자료인데 ③ 결과가 없으면 모델을 부르기 전에 '추가 검토 필요'."""
    import s5_judge.judge as real
    monkeypatch.setattr(pipeline, "judge", real.judge)
    monkeypatch.setattr(pipeline, "detect_document",
                        lambda doc, **kw: (_ for _ in ()).throw(DetectError("0쪽 탐지 실패")))

    class NoCall:
        model, effort = "fake", "low"

        def complete(self, *a, **k):
            pytest.fail("③ 결과가 없으면 모델을 부르면 안 됨")

    v = pipeline.run(preprocessed=_doc(tmp_path), judge_client=NoCall(), log_fn=lambda *a: None)["verdict"]

    assert v["overall"] == "추가 검토 필요"


def test_retrieve_is_serialized(tmp_path, calls, monkeypatch):
    """동시 요청에서 ④ 검색이 겹치지 않는다 (전역 검색기 캐시 보호)."""
    import threading
    import time as _t

    active, peak, lock = [0], [0], threading.Lock()

    def slow_retrieve(payload):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        _t.sleep(0.05)
        with lock:
            active[0] -= 1
        return {"evidence": [], "category_vote": {}}
    monkeypatch.setattr(pipeline, "retrieve", slow_retrieve)

    ts = [threading.Thread(target=pipeline.run, kwargs={"preprocessed": _doc(tmp_path), "log_fn": lambda *a: None})
          for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]

    assert peak[0] == 1


def test_analyze_rejects_bad_date(client, calls):
    r = client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")},
                    data={"post_date": "2026-02-30"})
    assert r.status_code == 422
    assert "judge" not in calls


def test_analyze_normalizes_date(client, calls):
    client.post("/analyze", files={"file": ("a.png", _png_bytes(), "image/png")},
                data={"post_date": " 2026-05-18 "})
    assert calls["retrieve"]["date"] == "2026-05-18"


# ---------------------------------------------------------------- 진행 상황 (POST /analyze/jobs)

def test_run_reports_each_stage_in_order(tmp_path, calls):
    seen = []
    pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None,
                 progress=lambda stage, status, **info: seen.append((stage, status, info.get("detail"))))

    order = [(s, st) for s, st, _ in seen]
    order = [x for i, x in enumerate(order) if i == 0 or order[i - 1] != x]   # 탐지 안쪽 진행 알림은 한 번으로
    assert order == [("detect", "running"), ("detect", "done"),
                                              ("retrieve", "running"), ("retrieve", "done"),
                                              ("judge", "running"), ("judge", "done")]
    details = {s: d for s, st, d in seen if st == "done"}
    assert details == {"detect": "후보 1개 · 글자 2줄", "retrieve": "근거 1건", "judge": "위험 후보 · 지적 0건"}


def test_detect_running_detail_follows_inner_steps(tmp_path, calls, monkeypatch):
    """③ 안쪽(OCR ∥ 전체 점검 ∥ 한국 특화 → 확대 재확인)이 '진행 중' 줄의 세부 문구로 나간다."""
    def detect(doc, progress=None, **kw):
        progress("general", "running", page=0)
        progress("korea", "running", page=0)
        progress("general", "done", page=0, count=3)
        progress("zoom", "running", page=0, n=2)
        progress("zoom", "done", page=0, n=2)
        return calls_detect(doc)
    calls_detect = pipeline.detect_document
    monkeypatch.setattr(pipeline, "detect_document", detect)
    monkeypatch.setattr(pipeline, "_ocr", lambda doc: ["줄"])

    seen = []
    pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None,
                 progress=lambda stage, status, **info: seen.append((stage, status, info.get("detail"))))
    running = [d for s, st, d in seen if s == "detect" and st == "running" and d]
    assert "한국 맥락 점검 중" in running
    assert "확대 재확인 2개 중" in running
    assert any("·" in d and d.endswith("점검 중") for d in running)   # 여러 경로가 같이 돌 때
    assert seen[-1][0] == "judge"                                       # 늦은 알림이 끝난 단계를 되돌리지 않음
    assert [st for s, st, _ in seen if s == "detect"][-1] == "done"


def test_detect_progress_text():
    out = []
    p = pipeline._DetectProgress(1, out.append)
    p.update("ocr", "running")
    p.update("general", "running", page=0)
    p.update("korea", "running", page=0)
    assert out[-1] == "글자·전체·한국 맥락 점검 중"
    p.update("ocr", "done")
    p.update("general", "error", page=0)
    assert out[-1] == "한국 맥락 점검 중"
    p.update("korea", "done", page=0, count=1)
    assert out[-1] == "후보 정리 중"
    p.update("zoom", "running", page=0, n=3)
    assert out[-1] == "확대 재확인 3개 중"
    many = []
    q = pipeline._DetectProgress(3, many.append)
    q.update("general", "running", page=1)
    assert many[-1] == "2/3쪽 · 전체 점검 중"


def test_run_marks_failed_stages_as_warn(tmp_path, calls, monkeypatch):
    monkeypatch.setattr(pipeline, "detect_document", lambda doc, **kw: 1 / 0)
    monkeypatch.setattr(pipeline, "retrieve", lambda p: {"evidence": [], "category_vote": {},
                                                         "warnings": ["검색 인덱스 로드 실패: 없음"]})
    seen = {}
    pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None,
                 progress=lambda stage, status, **info: seen.__setitem__(stage, status))
    assert seen == {"detect": "warn", "retrieve": "warn", "judge": "done"}


def test_broken_progress_callback_does_not_stop_the_run(tmp_path, calls):
    res = pipeline.run(preprocessed=_doc(tmp_path), log_fn=lambda *a: None,
                       progress=lambda *a, **k: 1 / 0)
    assert res["verdict"]["overall"] == "위험 후보"


def _wait(client, job_id, timeout=10):
    import time
    end = time.time() + timeout
    while time.time() < end:
        body = client.get(f"/analyze/jobs/{job_id}").json()
        if body["status"] != "running":
            return body
        time.sleep(0.05)
    raise AssertionError("작업이 끝나지 않음")


def test_job_reports_stages_and_result(client, calls):
    r = client.post("/analyze/jobs", files={"file": ("a.png", _png_bytes(), "image/png")},
                    data={"post_date": "2026-05-18"})
    assert r.status_code == 202
    started = r.json()
    assert started["status"] == "running"
    assert [s["key"] for s in started["stages"]] == ["preprocess", "detect", "retrieve", "judge", "approval"]
    assert started["stages"][0]["status"] == "done" and started["stages"][0]["detail"] == "1쪽"

    body = _wait(client, started["id"])
    assert body["status"] == "done" and body["error"] is None
    assert {s["key"]: s["status"] for s in body["stages"]} == {
        "preprocess": "done", "detect": "done", "retrieve": "done", "judge": "done",
        "approval": "skipped"}                       # 결재 키가 없으면 건너뜀
    assert body["result"]["verdict"]["overall"] == "위험 후보"
    assert body["result"]["approval_id"] is None
    assert "preprocessed" not in body["result"] and "trace" not in body["result"]
    assert calls["retrieve"]["date"] == "2026-05-18"


def test_job_registers_approval_when_key_set(client, monkeypatch):
    from backend.s6_approval import db
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    monkeypatch.setattr(db, "create_approval", lambda v: {"id": "appr-1"})
    r = client.post("/analyze/jobs", files={"file": ("a.png", _png_bytes(), "image/png")})
    body = _wait(client, r.json()["id"])
    assert body["result"]["approval_id"] == "appr-1"
    assert body["stages"][-1]["status"] == "done"


def test_job_crash_is_reported_as_error(client, monkeypatch):
    def boom(meta, candidates, evidence, client=None):
        raise RuntimeError("판결 서버 다운")
    monkeypatch.setattr(pipeline, "judge", boom)
    r = client.post("/analyze/jobs", files={"file": ("a.png", _png_bytes(), "image/png")})
    body = _wait(client, r.json()["id"])
    assert body["status"] == "error" and "RuntimeError" in body["error"]
    assert {s["key"]: s["status"] for s in body["stages"]}["judge"] == "error"


def test_job_rejects_bad_input_before_starting(client):
    assert client.post("/analyze/jobs", files={"file": ("a.json", b"{}", "application/json")}).status_code == 400
    assert client.post("/analyze/jobs", files={"file": ("a.png", _png_bytes(), "image/png")},
                       data={"post_date": "2026-13-01"}).status_code == 422


def test_unknown_job_is_404(client):
    assert client.get("/analyze/jobs/nope").status_code == 404


# ---------------------------------------------------------------- 검사한 이미지 (결재 화면용)

def _stored(tmp_path, doc_id="doc_abc123"):
    import json as _json
    d = tmp_path / doc_id / "model"
    d.mkdir(parents=True)
    img = d / "page_001_model.png"
    Image.new("RGB", (40, 30), "white").save(img)
    (tmp_path / doc_id / "preprocessed.json").write_text(_json.dumps({
        "document_id": doc_id,
        "pages": [{"page_number": 1, "original_image": str(img), "model_image": str(img),
                   "original_size": [40, 30], "model_size": [40, 30], "ocr": None}]}), encoding="utf-8")
    return doc_id


def test_upload_image_info_and_page(client, tmp_path):
    doc_id = _stored(tmp_path)
    info = client.get(f"/api/uploads/{doc_id}").json()
    assert info == {"document_id": doc_id, "pages": [{"page": 0, "width": 40, "height": 30}]}
    r = client.get(f"/api/uploads/{doc_id}/pages/0")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get(f"/api/uploads/{doc_id}/pages/1").status_code == 404


def test_upload_image_rejects_bad_ids_and_outside_paths(client, tmp_path):
    import json as _json
    assert client.get("/api/uploads/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/uploads/doc_zzz/pages/0").status_code == 404
    assert client.get("/api/uploads/doc_abcdef").status_code == 404          # 없는 문서
    # preprocessed.json 이 저장소 밖 파일을 가리키면 내주지 않는다
    doc_id = _stored(tmp_path, "doc_def456")
    meta = tmp_path / doc_id / "preprocessed.json"
    data = _json.loads(meta.read_text(encoding="utf-8"))
    outside = tmp_path.parent / "outside.png"
    Image.new("RGB", (5, 5)).save(outside)
    data["pages"][0]["model_image"] = str(outside)
    meta.write_text(_json.dumps(data), encoding="utf-8")
    assert client.get(f"/api/uploads/{doc_id}/pages/0").status_code == 404
