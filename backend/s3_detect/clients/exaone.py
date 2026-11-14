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


def available(timeout: float = 2) -> bool:
    base = _base()
    if not base:
        return False
    try:
        return httpx.get(f"{base}/health", timeout=timeout).status_code == 200
    except httpx.HTTPError:
        return False


def generate_json(prompt: str, images: list[bytes], schema: dict, timeout: float = 300) -> tuple[dict, dict]:
    content = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(p).decode()}}
               for p in images]
    content.append({"type": "text", "text": prompt})
    body = {"messages": [{"role": "user", "content": content}],
            "response_format": {"type": "json_object", "schema": schema},
            "temperature": 0}
    t0 = time.time()
    r = httpx.post(f"{_base()}/v1/chat/completions", json=body, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    text = data["choices"][0]["message"]["content"]
    return json.loads(text), {"model": data.get("model", "exaone"), "elapsed": round(time.time() - t0, 1),
                              "usage": data.get("usage", {})}
