"""Gemini 4 Carbon 호출 (REST).

effort: 모델이 생각하는 깊이. 전체 점검은 low, 확대 재확인은 ZOOM_EFFORT.
"""

from __future__ import annotations

import base64
import json
import os

import httpx

from shared.llm import LlmError, MissingKey, Reply, Retryable, Truncated, call

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = "gemini-4-carbon"


class GeminiError(LlmError):
    pass


def _image_part(png: bytes) -> dict:
    return {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode()}}


def generate_json(
    prompt: str,
    images: list[bytes],
    schema: dict,
    effort: str = "low",
    model: str = MODEL,
    timeout: float = 240,
    stage: str = "detect",
) -> tuple[dict, dict]:
    """이미지 + 프롬프트 → (JSON, {model, effort, elapsed, usage})."""
    body = {
        "contents": [{"role": "user", "parts": [*map(_image_part, images), {"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "thinkingConfig": {"thinkingLevel": effort},
        },
    }

    def send() -> Reply:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise MissingKey("GEMINI_API_KEY가 없어 이미지를 분석하지 못했어요")
        try:
            r = httpx.post(
                f"{BASE_URL}/{model}:generateContent", json=body, headers={"x-goog-api-key": key}, timeout=timeout
            )
        except httpx.HTTPError as e:
            raise Retryable(f"Gemini 연결 오류: {type(e).__name__}") from e
        if r.status_code in (429, 500, 502, 503, 504):
            raise Retryable(f"Gemini HTTP {r.status_code}")
        if r.status_code != 200:
            raise GeminiError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
        return _reply(r.json(), model, effort)

    reply = call(stage, model, send)
    return reply.data, {"model": reply.model, **reply.meta}


def _reply(data: dict, model: str, effort: str) -> Reply:
    candidate = (data.get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    usage = data.get("usageMetadata", {})
    finish = candidate.get("finishReason")
    reply = Reply(
        data=None,
        model=data.get("modelVersion", model),
        input_tokens=usage.get("promptTokenCount", 0),
        # 생각에 쓴 토큰도 출력 단가로 청구된다
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
        meta={"effort": effort, "usage": usage, "finish": finish},
    )
    if finish == "MAX_TOKENS":
        reply.meta["error"] = Truncated("Gemini 응답이 길이 제한에서 잘렸어요")
        return reply
    try:
        reply.data = json.loads(text)
    except json.JSONDecodeError:
        reply.meta["error"] = Retryable(f"Gemini 응답을 JSON으로 읽지 못했어요 ({finish})")
    else:
        if not isinstance(reply.data, dict):
            reply.meta["error"] = Retryable("Gemini 응답이 객체가 아니에요")
    return reply
