"""⑦ 수정안 이미지 — OpenAI 호출은 가짜로 바꿔서 돈 안 드는 테스트만."""

import base64
from types import SimpleNamespace

import pytest

from s7_regenerate import regenerate as rg
from shared.llm import MissingKey

AID = "6c7b0c0e-4beb-4dcd-9f3d-fd4e62feae5a"
APPROVAL = {
    "id": AID,
    "verdict_snapshot": {
        "upload_id": "doc_abcdef",
        "findings": [
            {"title": "탱크데이 재현", "suggestion": "'탱크' 문구를 빼세요."},
            {"title": "근거 없음", "suggestion": ""},
            {"title": "503 의미", "suggestion": "  가격 표기로 바꾸세요. "},
        ],
    },
}


class FakeImages:
    calls = []

    def edit(self, **kw):
        FakeImages.calls.append(kw)
        return SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(b"JPEGDATA").decode())],
            usage=SimpleNamespace(model_dump=lambda: {"input_tokens": 10, "output_tokens": 20}),
        )


class FakeClient:
    def __init__(self, **kw):
        self.images = FakeImages()


@pytest.fixture
def fake_openai(monkeypatch):
    import openai

    FakeImages.calls = []
    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "test")


def test_fixes_skip_empty_suggestions():
    fixes = rg.fixes_from_verdict(APPROVAL["verdict_snapshot"])
    assert [f["title"] for f in fixes] == ["탱크데이 재현", "503 의미"]
    assert fixes[1]["suggestion"] == "가격 표기로 바꾸세요."
    prompt = rg.build_prompt(fixes)
    assert "1. [탱크데이 재현] '탱크' 문구를 빼세요." in prompt and "2. [503 의미]" in prompt


def test_generate_returns_image_and_usage(tmp_path, fake_openai):
    src = tmp_path / "src.png"
    src.write_bytes(b"PNG")
    image, info = rg.generate(src, rg.fixes_from_verdict(APPROVAL["verdict_snapshot"]))
    assert image == b"JPEGDATA"
    assert info["usage"] == {"input_tokens": 10, "output_tokens": 20}
    call = FakeImages.calls[0]
    assert call["model"] == rg.DEFAULT_MODEL and call["output_format"] == "jpeg"


def test_missing_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingKey):
        rg.generate(tmp_path / "x", [])
