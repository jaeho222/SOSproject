"""Claude Opus 5.5 호출.

- 출력 형식은 구조화 출력(output_config.format)으로 고정한다.
  Opus 5.5는 tool_choice로 도구를 강제 호출하면 400 오류가 나므로 도구 방식은 쓰지 않는다.
- thinking은 끌 수 없고 깊이는 effort로만 조절한다. 기본값이 medium이라 명시적으로 넘긴다.
- 혐오·역사 비하 자료를 다루므로 안전 분류기가 거절할 수 있다.
  서버 측 fallback("default")을 켜 두고, 그래도 거절되면 output=None, stop_reason="refusal"로 돌려준다.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

from shared.llm import MissingKey, Reply, Retryable, Truncated, call

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class ClaudeResult:
    output: dict[str, Any] | None  # 거절·잘림이면 None
    model: str  # 실제로 응답한 모델 (fallback이 돌면 달라짐)
    stop_reason: str
    refusal_category: str | None = None
    usage: dict[str, int] = field(default_factory=dict)
    fallback_used: bool = False


class JudgeClient(Protocol):
    """테스트에서 가짜 클라이언트로 바꿔 끼울 수 있게 하는 인터페이스."""

    model: str
    effort: str

    def complete(self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]) -> ClaudeResult: ...


class ClaudeJudgeClient:
    def __init__(
        self, model: str | None = None, effort: str | None = None, max_tokens: int = 16000, client: Any = None
    ):
        self.model = model or os.getenv("JUDGE_MODEL") or DEFAULT_MODEL
        self.effort = effort or os.getenv("JUDGE_EFFORT") or "medium"
        self.max_tokens = max_tokens
        self._client = client

    def complete(self, system: str, content: list[dict[str, Any]], schema: dict[str, Any]) -> ClaudeResult:
        import anthropic

        def send() -> Reply:
            if self._client is None:
                if not os.getenv("ANTHROPIC_API_KEY"):
                    raise MissingKey("ANTHROPIC_API_KEY가 없어 자동 판결을 하지 못했어요")
                self._client = anthropic.Anthropic(max_retries=0, timeout=300)  # 재시도는 shared/llm.py가 한다
            try:
                response = self._client.beta.messages.create(
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=system,
                    messages=[{"role": "user", "content": content}],
                    output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
                )
            except (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
                raise Retryable(f"Claude 호출 실패: {type(e).__name__}") from e
            result = _to_result(response)
            reply = Reply(
                result, result.model, result.usage.get("input_tokens", 0), result.usage.get("output_tokens", 0)
            )
            if result.stop_reason == "max_tokens":
                reply.meta["error"] = Truncated(f"판결 응답이 {self.max_tokens} 토큰에서 잘렸어요")
            elif result.output is None and result.stop_reason != "refusal":
                reply.meta["error"] = Retryable("판결 응답을 JSON으로 읽지 못했어요")
            return reply

        # 비싼 호출이라 여기서는 한 번만 다시 하고, 그래도 안 되면 워커가 시간을 두고 다시 한다
        return call("judge", self.model, send, retries=1).data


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
