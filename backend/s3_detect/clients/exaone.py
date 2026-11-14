"""EXAONE 4.5 호출 — 팀원 맥의 llama-server (OpenAI 호환 API).

EXAONE_BASE_URL (.env) 이 안 열려 있으면 available() 이 False → detect 가 Carbon 으로 대신 돌린다.
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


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
    content = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(p).decode()}}
               for p in images]
    content.append({"type": "text", "text": prompt})
    # 모델 카드 권장값 (한국어·OCR 입력): temp 0.6, top_p 0.95, top_k 20, presence_penalty 1.5
    # EXAONE 4.5 는 thinking 이 기본으로 켜져 있음 → 탐지는 관찰이라 끈다 (속도)
    body = {"messages": [{"role": "user", "content": content}],
            "response_format": {"type": "json_object", "schema": schema},
            "temperature": 0.6, "top_p": 0.95, "top_k": 20, "presence_penalty": 1.5,
            "chat_template_kwargs": {"enable_thinking": False}}
    t0 = time.time()
    r = httpx.post(f"{_base()}/v1/chat/completions", json=body, headers=_headers(), timeout=timeout)
    r.raise_for_status()
    data = r.json()
    text = data["choices"][0]["message"]["content"]
    return json.loads(text), {"model": data.get("model", "exaone"), "elapsed": round(time.time() - t0, 1),
                              "usage": data.get("usage", {})}
