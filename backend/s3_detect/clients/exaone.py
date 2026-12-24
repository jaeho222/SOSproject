"""EXAONE 4.5 호출. 직접 띄운 OpenAI 호환 서버(llama-server 등)에 연결한다.

EXAONE_BASE_URL이 비었거나 응답이 없으면 available()이 False이고, 탐지는 Gemini로 한다.
"""

from __future__ import annotations

import base64
import json
import os

import httpx

from shared.llm import Reply, Retryable, call


def _base() -> str:
    return os.getenv("EXAONE_BASE_URL", "").rstrip("/")


def _headers() -> dict:
    # llama-server 를 --api-key 로 띄웠으면 .env 의 EXAONE_API_KEY 를 같이 보낸다
    key = os.getenv("EXAONE_API_KEY", "")
    return {"Authorization": f"Bearer {key}"} if key else {}


def available(timeout: float = 2) -> bool:
    base = _base()
    if not base:
        return False
    try:
        return httpx.get(f"{base}/health", headers=_headers(), timeout=timeout).status_code == 200
    except httpx.HTTPError:
        return False


def generate_json(prompt: str, images: list[bytes], schema: dict, timeout: float = 300) -> tuple[dict, dict]:
    content = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(p).decode()}}
        for p in images
    ]
    content.append({"type": "text", "text": prompt})
    # 모델 카드 권장값 (한국어·OCR 입력): temp 0.6, top_p 0.95, top_k 20, presence_penalty 1.5
    # EXAONE 4.5 는 thinking 이 기본으로 켜져 있음 → 탐지는 관찰이라 끈다 (속도)
    body = {
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object", "schema": schema},
        "temperature": 0.6,
        "top_p": 0.95,
        "top_k": 20,
        "presence_penalty": 1.5,
        "chat_template_kwargs": {"enable_thinking": False},
    }

    def send() -> Reply:
        try:
            r = httpx.post(f"{_base()}/v1/chat/completions", json=body, headers=_headers(), timeout=timeout)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise Retryable(f"EXAONE 연결 오류: {type(e).__name__}") from e
        data = r.json()
        usage = data.get("usage", {})
        # 직접 띄운 모델이라 호출 비용은 0이다
        reply = Reply(
            None,
            f"local/{data.get('model', 'exaone')}",
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            {"usage": usage},
        )
        try:
            reply.data = json.loads(data["choices"][0]["message"]["content"])
        except (KeyError, json.JSONDecodeError):
            reply.meta["error"] = Retryable("EXAONE 응답을 JSON으로 읽지 못했어요")
        return reply

    reply = call("detect", "local/exaone", send)
    return reply.data, {"model": reply.model, **reply.meta}
