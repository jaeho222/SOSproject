"""① upload → real ②~⑤ orchestration/validation → ⑥ register/read/decide.

Only OCR/model responses and Supabase transport are replaced. File conversion,
candidate merging, local TF-IDF retrieval, citation verification and API/DB
adapters run normally. No paid API calls or shared database writes.
"""
import io
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import pipeline
from backend.s1_input import api as upload_api
from backend.s1_input.server import app
from backend.s6_approval import db
from s3_detect import detect as detection
import s4_retrieve.retrieve as retrieval
import s5_judge.judge as judging
from s4_retrieve.rag.retriever import build_index
from s5_judge.clients.claude import ClaudeResult


class MemorySupabase:
    """Minimal Supabase transport, retaining snapshots and decision history."""
    def __init__(self):
        self.rows = {}
        self.history = []

    def table(self, name):
        assert name == "approvals"
        return ApprovalQuery(self)

    def rpc(self, name, payload):
        assert name == "process_approval"
        row = self.rows[payload["p_approval_id"]]
        assert row["status"] == "pending"
        row["status"] = payload["p_action"]
        self.history.append(deepcopy(payload))
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=deepcopy(row)))


class ApprovalQuery:
    def __init__(self, store):
        self.store = store
        self.insert_data = None
        self.row_id = None

    def insert(self, data):
        self.insert_data = deepcopy(data)
        return self

    def select(self, fields):
        assert fields == "*"
        return self

    def eq(self, field, value):
        assert field == "id"
        self.row_id = value
        return self

    def maybe_single(self):
        return self

    def execute(self):
        if self.insert_data is not None:
            row = {"id": str(uuid4()), **self.insert_data}
            self.store.rows[row["id"]] = row
            return SimpleNamespace(data=[deepcopy(row)])
        return SimpleNamespace(data=deepcopy(self.store.rows.get(self.row_id)))


class ModelClient:
    model, effort = "offline-model", "medium"

    def __init__(self):
        self.evidence_id = "lex:탱크데이"
        self.content = None

    def complete(self, system, content, schema):
        self.content = content
        return ClaudeResult(output={
            "findings": [{
                "title": "게시일과 탱크데이 문구", "problem": "역사적 맥락과 충돌",
                "explanation": "게시일과 문구를 함께 검토해야 합니다.",
                "risk_level": "medium", "confidence": "high",
                "candidate_ids": ["p0-c1"], "evidence_ids": [self.evidence_id],
                "suggestion": "문구를 수정하세요.",
            }], "approver_summary": "게시 전 검토가 필요합니다.",
        }, model=self.model, stop_reason="end_turn")


@pytest.fixture(scope="module")
def local_index(tmp_path_factory):
    out = tmp_path_factory.mktemp("workflow_index")
    entries = Path(retrieval.__file__).parent / "context_db" / "entries"
    build_index([str(p) for p in sorted(entries.glob("*.json"))], str(out),
                backend="tfidf", log=lambda *args: None)
    return out


@pytest.fixture
def flow(tmp_path, local_index, monkeypatch):
    monkeypatch.setattr(upload_api, "_storage_dir", lambda: tmp_path)
    monkeypatch.setenv("USE_EXAONE", "")
    monkeypatch.setattr(detection, "USE_EXAONE", False)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "offline-test-key")
    monkeypatch.setenv("RAG_INDEX", str(local_index))
    monkeypatch.setattr(retrieval, "_retriever", None)
    monkeypatch.setattr(retrieval, "_load_error", None)
    monkeypatch.setattr(retrieval.remote, "snapshot", lambda: None)
    store, model = MemorySupabase(), ModelClient()
    monkeypatch.setattr(db, "get_supabase", lambda: store)
    monkeypatch.setattr(judging, "ClaudeJudgeClient", lambda: model)

    def ocr(doc):
        for page in doc["pages"]:
            assert Path(page["original_image"]).is_file()
            page["ocr"] = {"full_text": "탱크데이", "blocks": []}

    def generate(prompt, images, schema, effort="low"):
        assert images[0].startswith(b"\x89PNG")
        return {
            "scene": "마케팅 포스터", "texts": [{"text": "5월 한정"}],
            "candidates": [{"category": "text", "description": "탱크데이 문구", "text": "탱크데이",
                            "bbox": [100, 100, 300, 900], "small_detail": False, "certain": True,
                            "search_hints": ["탱크데이"]}],
        }, {"elapsed": 0}

    monkeypatch.setattr(pipeline, "run_document_ocr", ocr)
    monkeypatch.setattr(detection.gemini, "generate_json", generate)
    return TestClient(app), store, model, tmp_path


def upload_file(kind):
    if kind == "pdf":
        with pymupdf.open() as pdf:
            pdf.new_page(width=72, height=100)
            pdf.new_page(width=72, height=100)
            return "poster.pdf", pdf.tobytes(), "application/pdf"
    buf = io.BytesIO()
    Image.new("RGB", (180, 100), "white").save(buf, format=kind.upper())
    return f"poster.{kind}", buf.getvalue(), f"image/{kind}"


@pytest.mark.parametrize("kind", ["png", "webp", "pdf"])
@pytest.mark.parametrize("action", ["approved", "rejected", "revision_requested"])
def test_upload_to_decision(flow, kind, action):
    client, store, model, storage = flow
    response = client.post("/analyze", files={"file": upload_file(kind)}, data={
        "text": "탱크데이 프로모션", "post_date": "2026-05-18", "channel": "현수막", "target_country": "KR",
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["warnings"] == []
    assert body["verdict"]["overall"] == "위험 후보"
    finding = body["verdict"]["findings"][0]
    assert finding["risk_level"] == "high"  # 실제 채널 가중
    assert finding["evidence"][0]["id"] == "lex:탱크데이"
    assert finding["locations"][0]["page"] == 0
    assert finding["locations"][0]["bbox"] == [100, 100, 300, 900]
    assert "탱크데이" in body["candidates"]["ocr_texts"]
    assert len(body["candidates"]["pages"]) == (2 if kind == "pdf" else 1)
    assert not list(storage.glob("upload_*"))
    assert list(storage.glob("doc_*/preprocessed.json"))
    assert "2026-05-18" in str(model.content) and "현수막" in str(model.content)

    approval_id = body["approval_id"]
    pending = client.get(f"/api/approvals/{approval_id}")
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending"
    assert pending.json()["verdict_snapshot"] == body["verdict"]
    decision = client.post(f"/api/approvals/{approval_id}/decision", json={
        "action": action, "reviewer_id": "integration-reviewer", "comment": "검토 완료",
    })
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == action
    assert client.get(f"/api/approvals/{approval_id}").json()["status"] == action
    assert store.history == [{"p_approval_id": approval_id, "p_action": action,
                              "p_reviewer_id": "integration-reviewer", "p_comment": "검토 완료"}]


def test_unverified_citation_stays_review_required_in_approval(flow):
    client, store, model, _ = flow
    model.evidence_id = "not-in-retrieval"
    body = client.post("/analyze", files={"file": upload_file("png")}).json()
    assert body["verdict"]["overall"] == "추가 검토 필요"
    assert body["verdict"]["findings"][0]["evidence"] == []
    assert store.rows[body["approval_id"]]["verdict_snapshot"] == body["verdict"]


def test_detection_failure_is_registered_as_review_required(flow, monkeypatch):
    client, store, model, _ = flow

    def fail(*args, **kwargs):
        raise TimeoutError("model timed out")

    monkeypatch.setattr(detection.gemini, "generate_json", fail)
    body = client.post("/analyze", files={"file": upload_file("png")}).json()
    assert body["verdict"]["overall"] == "추가 검토 필요"
    assert body["candidates"] is None
    assert model.content is None
    assert body["warnings"]
    assert store.rows[body["approval_id"]]["verdict_snapshot"]["overall"] == "추가 검토 필요"


def test_registration_failure_keeps_real_verdict(flow, monkeypatch):
    client, _, _, _ = flow

    def fail():
        raise ConnectionError("database unavailable")

    monkeypatch.setattr(db, "get_supabase", fail)
    body = client.post("/analyze", files={"file": upload_file("png")}).json()
    assert body["approval_id"] is None
    assert body["verdict"]["overall"] == "위험 후보"
    assert any("⑥ 결재 등록 실패" in warning for warning in body["warnings"])
