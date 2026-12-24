"""모델 호출은 모두 call()을 지난다. 재시도, 잘린 응답 감지, 예산 확인, 토큰·비용·지연 기록을 여기서 한다.

워커가 observe()로 두 함수를 건다. before(stage)는 호출 직전(예산 확인), after(record)는 호출 직후(기록)에 불린다.
재시도도 돈이 나가므로 한 번씩 따로 확인하고 따로 기록한다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import Executor, Future
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field
from datetime import date
from typing import Any

# 100만 토큰당 (입력, 출력) 달러. 2026-12-25에 각 회사 가격표에서 확인했다.
# gpt-image는 글자 입력(5)과 그림 입력(8) 중 비싼 쪽으로 계산한다.
PRICES = {
    "gemini-4-carbon": (4.0, 20.0),
    "claude-opus-5-5": (4.0, 20.0),
    "gpt-image-2.6-flare": (8.0, 30.0),
}
# 모르는 모델은 예산 상한이 뚫리지 않도록 비싸게 계산한다.
FALLBACK_PRICE = (10.0, 50.0)
PRICES_CHECKED = date(2026, 12, 25)


class LlmError(RuntimeError):
    """모델 호출 실패. retryable이면 잠시 뒤 다시 해 볼 가치가 있다."""

    retryable = False


class Retryable(LlmError):
    retryable = True


class Truncated(Retryable):
    """출력이 길이 제한에서 잘렸다. 반쪽짜리 JSON을 성공으로 취급하지 않는다."""


class MissingKey(LlmError):
    """API 키가 없다. 다시 시도해도 같다."""


class BudgetExceeded(LlmError):
    """오늘 예산을 다 썼다."""


@dataclass
class Reply:
    data: Any
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    meta: dict = field(default_factory=dict)


_hooks: ContextVar[tuple[Callable | None, Callable | None]] = ContextVar("llm_hooks", default=(None, None))


@contextmanager
def observe(before: Callable[[str], None] | None, after: Callable[[dict], None] | None):
    token = _hooks.set((before, after))
    try:
        yield
    finally:
        _hooks.reset(token)


def submit(pool: Executor, fn: Callable, *args, **kwargs) -> Future:
    """스레드에서 부르는 모델 호출도 예산 확인과 기록을 거치게 한다. 스레드는 contextvar를 물려받지 않는다."""
    return pool.submit(copy_context().run, fn, *args, **kwargs)


def _price(model: str) -> tuple[float, float]:
    if model.startswith("local/"):
        return 0.0, 0.0
    # 응답의 모델 이름에는 날짜가 붙기도 한다 (gemini-4-carbon-001)
    return next((p for name, p in PRICES.items() if model.startswith(name)), FALLBACK_PRICE)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = _price(model)
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def call(stage: str, model: str, send: Callable[[], Reply], *, retries: int = 2, backoff: float = 2.0) -> Reply:
    before, after = _hooks.get()
    for attempt in range(retries + 1):
        if before:
            before(stage)
        record = {"stage": stage, "model": model, "input_tokens": 0, "output_tokens": 0, "error": None}
        started = time.monotonic()
        try:
            reply = send()
            record.update(model=reply.model, input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
            if error := reply.meta.pop("error", None):  # 돈은 나갔지만 쓸 수 없는 응답
                raise error
            reply.meta["elapsed"] = round(time.monotonic() - started, 1)
            return reply
        except Exception as error:
            record["error"] = type(error).__name__
            if not getattr(error, "retryable", False) or attempt == retries:
                raise
        finally:
            record["latency_ms"] = round((time.monotonic() - started) * 1000)
            record["cost_usd"] = cost_usd(record["model"], record["input_tokens"], record["output_tokens"])
            if after and record["error"] != "MissingKey":
                after(record)
        time.sleep(backoff * (attempt + 1))
    raise AssertionError("여기에 오지 않는다")
