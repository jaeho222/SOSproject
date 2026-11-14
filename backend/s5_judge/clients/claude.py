"""Claude Opus 5.5 호출 래퍼.

- 출력 형식은 구조화 출력(output_config.format)으로 고정한다.
  Opus 5.5는 tool_choice로 도구를 강제 호출하면 400 오류가 나므로 도구 방식은 쓰지 않는다.
- thinking은 끌 수 없고 깊이는 effort로만 조절한다. 기본값이 medium이라 명시적으로 넘긴다.
- 혐오·역사 비하 자료를 다루므로 안전 분류기가 거절할 수 있다.
  서버 측 fallback("default")을 켜 두고, 그래도 거절되면 refused=True로 돌려준다.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class ClaudeResult:
    output: Optional[dict[str, Any]]  # 거절·잘림이면 None
    model: str  # 실제로 응답한 모델 (fallback이 돌면 달라짐)
    stop_reason: str
    refusal_category: Optional[str] = None
    usage: dict[str, int] = field(default_factory=dict)
    fallback_used: bool = False


class JudgeClient(Protocol):
    """테스트에서 가짜 클라이언트로 바꿔 끼울 수 있게 하는 인터페이스."""

    model: str
    effort: str

    def complete(self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]) -> ClaudeResult: ...


class ClaudeJudgeClient:
    def __init__(
        self,
        model: str | None = None,
        effort: str | None = None,
        max_tokens: int = 16000,
        use_fallback: bool = True,
        client: Any = None,
    ):
        import anthropic

        self.model = model or os.getenv("JUDGE_MODEL", DEFAULT_MODEL)
        self.effort = effort or os.getenv("JUDGE_EFFORT", "medium")
        self.max_tokens = max_tokens
        self.use_fallback = use_fallback
        # 키는 환경변수(ANTHROPIC_API_KEY)에서 읽는다. 코드에 키를 적지 않는다.
        self._client = client or anthropic.Anthropic()

    def complete(self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]) -> ClaudeResult:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        if self.use_fallback:
            response = self._client.beta.messages.create(
                betas=[FALLBACK_BETA], fallbacks="default", **kwargs
            )
        else:
            response = self._client.messages.create(**kwargs)
        return _to_result(response)


def _to_result(response: Any) -> ClaudeResult:
    usage = {}
    if getattr(response, "usage", None) is not None:
        usage = {
            "input_tokens": getattr(response.usage, "input_tokens", 0) or 0,
            "output_tokens": getattr(response.usage, "output_tokens", 0) or 0,
        }
    fallback_used = any(getattr(b, "type", None) == "fallback" for b in response.content)

    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        return ClaudeResult(
            output=None,
            model=response.model,
            stop_reason="refusal",
            refusal_category=getattr(details, "category", None) if details else None,
            usage=usage,
            fallback_used=fallback_used,
        )
    if response.stop_reason == "max_tokens":
        return ClaudeResult(None, response.model, "max_tokens", usage=usage, fallback_used=fallback_used)

    texts = [b.text for b in response.content if getattr(b, "type", None) == "text"]
    if not texts:
        return ClaudeResult(None, response.model, response.stop_reason, usage=usage, fallback_used=fallback_used)
    # fallback 모델이 출력을 이어 쓰면 JSON이 여러 텍스트 블록에 나뉠 수 있다.
    # 전체를 이어 붙여 먼저 시도하고, 안 되면 마지막 블록(처음부터 다시 쓴 경우)을 쓴다.
    output = None
    for candidate in ("".join(texts), texts[-1]):
        try:
            output = json.loads(candidate)
            break
        except json.JSONDecodeError:
            continue
    if not isinstance(output, dict):
        # 해석할 수 없는 출력은 예외 대신 실패 결과로 돌려준다 (judge가 '추가 검토 필요'로 처리)
        return ClaudeResult(None, response.model, "parse_error", usage=usage, fallback_used=fallback_used)
    return ClaudeResult(
        output=output,
        model=response.model,
        stop_reason=response.stop_reason,
        usage=usage,
        fallback_used=fallback_used,
    )
