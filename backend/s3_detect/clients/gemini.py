"""Gemini 4 Carbon 호출 (REST). 모델 ID: gemini-4-carbon

effort: "low" = 전체 점검, "high" = 확대 재확인
키는 레포 루트 .env 의 GEMINI_API_KEY 에서 읽는다.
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

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = "gemini-4-carbon"


class GeminiError(RuntimeError):
    pass


def _image_part(png: bytes) -> dict:
    return {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode()}}


def generate_json(prompt: str, images: list[bytes], schema: dict, effort: str = "low",
                  model: str = MODEL, timeout: float = 240, retries: int = 2) -> tuple[dict, dict]:
    """이미지 + 프롬프트 → JSON. (결과, 메타{elapsed, usage, model}) 반환."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise GeminiError("GEMINI_API_KEY 가 .env 에 없음")
    body = {
        "contents": [{"role": "user", "parts": [*map(_image_part, images), {"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "thinkingConfig": {"thinkingLevel": effort},
        },
    }
    url = f"{BASE_URL}/{model}:generateContent"
    last: Exception | None = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            r = httpx.post(url, json=body, headers={"x-goog-api-key": key}, timeout=timeout)
        except httpx.HTTPError as e:
            last = GeminiError(f"네트워크 오류: {e!r}")
        else:
            if r.status_code == 200:
                data = r.json()
                cand = (data.get("candidates") or [{}])[0]
                parts = cand.get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                meta = {"model": data.get("modelVersion", model), "effort": effort,
                        "elapsed": round(time.time() - t0, 1), "usage": data.get("usageMetadata", {}),
                        "finish": cand.get("finishReason")}
                try:
                    return json.loads(text), meta
                except json.JSONDecodeError:
                    last = GeminiError(f"JSON 파싱 실패 ({meta['finish']}): {text[:300]}")
            elif r.status_code in (429, 500, 502, 503, 504):
                last = GeminiError(f"HTTP {r.status_code}: {r.text[:300]}")
            else:
                raise GeminiError(f"HTTP {r.status_code}: {r.text[:500]}")
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    raise last  # type: ignore[misc]
