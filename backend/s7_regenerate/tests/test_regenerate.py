"""⑦ 수정안 이미지 — OpenAI 호출은 가짜로 바꿔서 돈 안 드는 테스트만."""
import base64
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from backend.s7_regenerate import regenerate as rg  # noqa: E402

AID = "6c7b0c0e-4beb-4dcd-9f3d-fd4e62feae5a"
APPROVAL = {"id": AID, "verdict_snapshot": {"upload_id": "doc_abcdef", "findings": [
    {"title": "탱크데이 재현", "suggestion": "'탱크' 문구를 빼세요."},
    {"title": "근거 없음", "suggestion": ""},
    {"title": "503 의미", "suggestion": "  가격 표기로 바꾸세요. "},
]}}


class FakeImages:
    calls = []

    def edit(self, **kw):
        FakeImages.calls.append(kw)
        return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(b"JPEGDATA").decode())],
                               usage=SimpleNamespace(model_dump=lambda: {"input_tokens": 10, "output_tokens": 20}))


class FakeClient:
    def __init__(self, **kw):
        self.images = FakeImages()


@pytest.fixture
def fake_openai(monkeypatch):
    import openai
    FakeImages.calls = []
    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("REGENERATE_MAX_PER_APPROVAL", "2")


def test_fixes_skip_empty_suggestions():
    fixes = rg.fixes_from_verdict(APPROVAL["verdict_snapshot"])
    assert [f["title"] for f in fixes] == ["탱크데이 재현", "503 의미"]
    assert fixes[1]["suggestion"] == "가격 표기로 바꾸세요."
    prompt = rg.build_prompt(fixes)
    assert "1. [탱크데이 재현] '탱크' 문구를 빼세요." in prompt and "2. [503 의미]" in prompt


def test_regenerate_saves_image_and_meta(tmp_path, fake_openai):
    src = tmp_path / "src.png"
    src.write_bytes(b"PNG")
    info = rg.regenerate(tmp_path, APPROVAL, src)
    assert info["file"] == "01.jpg"
    assert (tmp_path / "regenerated" / AID / "01.jpg").read_bytes() == b"JPEGDATA"
    assert info["usage"] == {"input_tokens": 10, "output_tokens": 20}
    call = FakeImages.calls[0]
    assert call["model"] == rg.DEFAULT_MODEL and call["output_format"] == "jpeg"
    assert [i["file"] for i in rg.list_results(tmp_path, AID)] == ["01.jpg"]


def test_limit_per_approval(tmp_path, fake_openai):
    src = tmp_path / "src.png"
    src.write_bytes(b"PNG")
    rg.regenerate(tmp_path, APPROVAL, src)
    rg.regenerate(tmp_path, APPROVAL, src)
    with pytest.raises(rg.RegenerateError) as e:
        rg.regenerate(tmp_path, APPROVAL, src)
    assert e.value.status == 429
    assert len(FakeImages.calls) == 2


def test_no_suggestions_or_key(tmp_path, monkeypatch):
    with pytest.raises(rg.RegenerateError):
        rg.regenerate(tmp_path, {"id": AID, "verdict_snapshot": {"findings": [{"title": "x"}]}}, tmp_path / "x")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(rg.RegenerateError) as e:
        rg.regenerate(tmp_path, APPROVAL, tmp_path / "x")
    assert e.value.status == 503


def test_file_endpoint_rejects_bad_names(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.s1_input.server import app

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    d = tmp_path / "regenerated" / AID
    d.mkdir(parents=True)
    (d / "01.jpg").write_bytes(b"JPEGDATA")
    (tmp_path / "secret.jpg").write_bytes(b"NO")
    c = TestClient(app)
    assert c.get(f"/api/approvals/{AID}/regenerations/01.jpg").content == b"JPEGDATA"
    assert c.get(f"/api/approvals/{AID}/regenerations/..%2F..%2Fsecret.jpg").status_code == 404
    assert c.get(f"/api/approvals/{AID}/regenerations/x.png").status_code == 404
    assert c.get("/api/approvals/not-a-uuid/regenerations").status_code == 422
