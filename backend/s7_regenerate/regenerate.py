"""⑦ 재생성: 판결의 '수정 제안'을 반영해 GPT 이미지 모델로 원본을 고친다.

환경변수: OPENAI_API_KEY(필수), OPENAI_IMAGE_MODEL, OPENAI_IMAGE_QUALITY
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

from shared.llm import LlmError, MissingKey, Reply, Retryable, call

DEFAULT_MODEL = "gpt-image-2.6-flare"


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


def generate(source_image: Path, fixes: list[dict]) -> tuple[bytes, dict]:
    """(JPEG 바이트, {model, quality, seconds, usage, prompt})."""
    import openai

    model = os.getenv("OPENAI_IMAGE_MODEL") or DEFAULT_MODEL
    quality = os.getenv("OPENAI_IMAGE_QUALITY") or "medium"
    prompt = build_prompt(fixes)

    def send() -> Reply:
        if not os.getenv("OPENAI_API_KEY"):
            raise MissingKey("OPENAI_API_KEY가 없어 이미지를 만들 수 없어요")
        client = openai.OpenAI(timeout=240, max_retries=0)
        try:
            with source_image.open("rb") as f:
                res = client.images.edit(
                    model=model, image=f, prompt=prompt, quality=quality, size="auto", output_format="jpeg"
                )
        except openai.BadRequestError as e:
            raise LlmError("이미지 모델이 이 수정 요청을 거절했어요") from e
        except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError) as e:
            raise Retryable(f"이미지 모델 호출 실패: {type(e).__name__}") from e
        usage = res.usage.model_dump() if getattr(res, "usage", None) else {}
        reply = Reply(None, model, usage.get("input_tokens") or 0, usage.get("output_tokens") or 0, {"usage": usage})
        image = res.data[0].b64_json if res.data else None
        if image:
            reply.data = base64.b64decode(image)
        else:
            reply.meta["error"] = Retryable("이미지 모델이 그림을 돌려주지 않았어요")
        return reply

    reply = call("regenerate", model, send, retries=1)
    return reply.data, {
        "model": reply.model,
        "quality": quality,
        "prompt": prompt,
        "seconds": reply.meta["elapsed"],
        "usage": reply.meta["usage"],
    }
