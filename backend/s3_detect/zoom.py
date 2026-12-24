"""③ 탐지 — 이주호: 원본 잘라 확대 → Carbon 재확인

축소본이 아니라 **원본 해상도**에서 잘라야 한다. 줄인 이미지를 확대하면 깨진 픽셀만 커진다.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from s3_detect.clients import gemini
from shared.schemas.candidates import Candidate, Source

PROMPT = (Path(__file__).parent / "prompts" / "zoom.md").read_text(encoding="utf-8")

SCHEMA = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "matches_previous": {"type": "boolean"},
        "correction": {"type": "string"},
        "text": {"type": "string"},
        "certain": {"type": "boolean"},
        "search_hints": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["description", "matches_previous", "correction", "text", "certain", "search_hints"],
}

PAD = 0.25  # bbox 주변 여유 (bbox 크기 대비)
MIN_SIDE = 96  # 너무 작은 조각은 최소 이 크기(px)까지 넓혀서 자름
SCALE = 2


def crop(original: Image.Image, bbox: list[int]) -> bytes:
    W, H = original.size
    y0, x0, y1, x1 = (bbox[0] / 1000 * H, bbox[1] / 1000 * W, bbox[2] / 1000 * H, bbox[3] / 1000 * W)
    h, w = y1 - y0, x1 - x0
    py, px = max(h * PAD, (MIN_SIDE - h) / 2, 0), max(w * PAD, (MIN_SIDE - w) / 2, 0)
    box = (int(max(0, x0 - px)), int(max(0, y0 - py)), int(min(W, x1 + px)), int(min(H, y1 + py)))
    piece = original.crop(box)
    piece = piece.resize((piece.width * SCALE, piece.height * SCALE), Image.LANCZOS)
    buf = io.BytesIO()
    piece.save(buf, "PNG")
    return buf.getvalue()


def recheck(c: Candidate, original: Image.Image, overview_png: bytes, effort: str = "low") -> tuple[Candidate, dict]:
    """후보 하나를 확대 재확인해서 갱신된 후보를 돌려준다."""
    prompt = PROMPT.format(category=c.category.value, description=c.description, text=c.text or "(없음)")
    res, meta = gemini.generate_json(
        prompt, [overview_png, crop(original, c.bbox)], SCHEMA, effort=effort, stage="zoom"
    )
    out = c.model_copy(deep=True)
    out.sources = list(dict.fromkeys([*out.sources, Source.zoom]))
    out.certain = bool(res.get("certain"))
    out.search_hints = list(dict.fromkeys([*out.search_hints, *res.get("search_hints", [])]))
    if res.get("text") and (not out.text or not res.get("matches_previous")):
        out.text = res["text"]  # 앞 묘사와 다르면 확대본에서 읽은 글자가 맞다
    if res.get("matches_previous"):
        out.zoom_note = f"확대 확인: {res['description']}"
    else:
        out.zoom_note = f"확대 결과 앞 묘사와 다름 — {res.get('correction', '')}"
        out.description = res["description"]
    return out, meta
