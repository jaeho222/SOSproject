"""⑦ 수정안 이미지 — 판결의 '수정 제안'을 반영해 GPT 이미지 모델로 원본을 고친다.

- 입력: 결재 한 건(verdict_snapshot)과 ① 저장소의 원본 이미지 1쪽
- 출력: 저장소 regenerated/{결재 id}/NN.jpg + NN.json (프롬프트·모델·토큰 사용량)
- 환경변수: OPENAI_API_KEY (필수), OPENAI_IMAGE_MODEL (기본 gpt-image-2.6-flare),
  OPENAI_IMAGE_QUALITY (기본 medium), REGENERATE_MAX_PER_APPROVAL (기본 5, 공개 주소에서 비용 폭주 방지)
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEFAULT_MODEL = "gpt-image-2.6-flare"
_lock = threading.Lock()   # 한 번에 하나만 만든다 (서버 한 대, 비용·메모리 보호)


class RegenerateError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 실패. status 는 HTTP 코드."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def fixes_from_verdict(verdict: dict) -> list[dict]:
    """수정 제안이 있는 지적만 [{title, suggestion}] 로."""
    out = []
    for f in verdict.get("findings") or []:
        s = (f.get("suggestion") or "").strip()
        if s:
            out.append({"title": (f.get("title") or "").strip(), "suggestion": s})
    return out


def build_prompt(fixes: list[dict]) -> str:
    lines = "\n".join(f"{i}. [{x['title']}] {x['suggestion']}" for i, x in enumerate(fixes, 1))
    return (
        "Edit this Korean marketing image so that it no longer carries the historical or cultural risks "
        "a reviewer found. Keep everything else as close to the original as possible: layout, composition, "
        "product, brand colors, photographic style, lighting and aspect ratio.\n\n"
        "Apply only these fixes (written in Korean by the reviewer):\n"
        f"{lines}\n\n"
        "Rules:\n"
        "- Any Korean text that remains or is newly added must be spelled exactly and be clearly legible.\n"
        "- Do not add logos, slogans, dates, numbers or symbols that the fixes do not ask for.\n"
        "- When a fix says to remove text or an element, remove it cleanly and fill the background naturally.\n"
        "- If a fix offers several alternatives, pick the single most natural one for this image."
    )


def _out_dir(storage: Path, approval_id: str) -> Path:
    return storage / "regenerated" / approval_id


def list_results(storage: Path, approval_id: str) -> list[dict]:
    d = _out_dir(storage, approval_id)
    if not d.is_dir():
        return []
    out = []
    for meta in sorted(d.glob("*.json")):
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (d / info.get("file", "")).is_file():
            out.append(info)
    return out


def regenerate(storage: Path, approval: dict, source_image: Path) -> dict:
    approval_id = str(approval["id"])
    fixes = fixes_from_verdict(approval.get("verdict_snapshot") or {})
    if not fixes:
        raise RegenerateError("수정 제안이 없어 이미지를 다시 만들 수 없습니다.")
    if not os.getenv("OPENAI_API_KEY"):
        raise RegenerateError("서버에 OPENAI_API_KEY 가 없어 이미지를 만들 수 없습니다.", 503)

    limit = int(os.getenv("REGENERATE_MAX_PER_APPROVAL", "5"))
    if not _lock.acquire(blocking=False):
        raise RegenerateError("다른 이미지를 만드는 중입니다. 잠시 뒤 다시 시도해 주세요.", 429)
    try:
        done = list_results(storage, approval_id)
        if len(done) >= limit:
            raise RegenerateError(f"이 결재 건은 이미 {limit}번 만들었습니다 (비용 보호용 상한).", 429)

        from openai import APIError, BadRequestError, OpenAI   # 이 기능을 쓸 때만 필요

        model = os.getenv("OPENAI_IMAGE_MODEL", DEFAULT_MODEL)
        quality = os.getenv("OPENAI_IMAGE_QUALITY", "medium")
        prompt = build_prompt(fixes)
        client = OpenAI(timeout=240)
        t = time.time()
        try:
            with open(source_image, "rb") as fh:
                res = client.images.edit(model=model, image=fh, prompt=prompt, quality=quality,
                                         size="auto", output_format="jpeg")
        except BadRequestError as e:
            raise RegenerateError(f"OpenAI 가 이 수정 요청을 거절했습니다: {getattr(e, 'message', e)}") from e
        except APIError as e:
            raise RegenerateError(f"OpenAI 이미지 생성 실패: {getattr(e, 'message', e)}", 502) from e
        seconds = round(time.time() - t, 1)

        b64 = res.data[0].b64_json if res.data else None
        if not b64:
            raise RegenerateError("OpenAI 가 이미지를 돌려주지 않았습니다.", 502)

        d = _out_dir(storage, approval_id)
        d.mkdir(parents=True, exist_ok=True)
        n = len(done) + 1
        while (d / f"{n:02d}.jpg").exists():
            n += 1
        name = f"{n:02d}.jpg"
        (d / name).write_bytes(base64.b64decode(b64))
        usage = res.usage.model_dump() if getattr(res, "usage", None) else None
        info = {"file": name, "model": model, "quality": quality, "seconds": seconds,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "fixes": fixes,
                "prompt": prompt, "usage": usage}
        (d / f"{n:02d}.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return info
    finally:
        _lock.release()
