"""
Retry and adaptive concurrency for every LLM provider.

ResilientProvider wraps any LLMProvider. It retries transient failures
(rate limits, overload, 5xx, connection errors) with exponential backoff and
jitter, honouring the server's Retry-After, and gates how many requests are in
flight with an AIMD limiter: the limit halves when the API pushes back
(429 / 503 / 529) and grows back by about one slot per window of successful
requests. Parallel callers (batch classification workers) therefore slow down
together instead of stampeding an overloaded API.

Providers themselves make a single attempt and report the HTTP status and
Retry-After on LLMResponseError; all retry policy lives here.
"""

import random
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from .base import LLMConnectionError, LLMProvider, LLMQuotaExhaustedError, LLMResponse, LLMResponseError

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504, 529})
# Statuses meaning "too much load": shrink concurrency, not just wait.
THROTTLE_STATUS_CODES = frozenset({429, 503, 529})

DEFAULT_MAX_CONCURRENCY = 8


@dataclass(frozen=True)
class RetryPolicy:
    # 6 attempts back off ~2+4+8+16+32s: long enough to outlast a
    # per-minute quota window even when the server gives no wait hint.
    max_attempts: int = 6
    base_delay: float = 2.0  # seconds before the first retry
    max_delay: float = 60.0  # cap on computed backoff
    max_retry_after: float = 120.0  # cap on a server-requested wait

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")


class AdaptiveConcurrencyLimiter:
    """AIMD gate on requests in flight, shared by all threads using a provider."""

    def __init__(
        self,
        max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
        *,
        min_concurrency: int = 1,
        decrease_cooldown: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        if max_concurrency < 1 or min_concurrency < 1 or min_concurrency > max_concurrency:
            raise ValueError("need 1 <= min_concurrency <= max_concurrency")
        self._max = max_concurrency
        self._min = min_concurrency
        self._limit = float(max_concurrency)
        self._in_flight = 0
        self._cooldown = decrease_cooldown
        self._clock = clock
        self._last_decrease = float("-inf")
        self._cond = threading.Condition()

    @property
    def limit(self) -> int:
        return max(self._min, int(self._limit))

    @property
    def max_concurrency(self) -> int:
        return self._max

    def acquire(self) -> None:
        with self._cond:
            while self._in_flight >= self.limit:
                self._cond.wait()
            self._in_flight += 1

    def release(self, outcome: str) -> None:
        """outcome: "success", "throttled" or "error"."""
        with self._cond:
            self._in_flight -= 1
            if outcome == "throttled":
                now = self._clock()
                # Requests already in flight when the API started pushing back
                # all fail together: count that as one signal, not N halvings.
                if now - self._last_decrease >= self._cooldown:
                    self._limit = max(float(self._min), self._limit / 2)
                    self._last_decrease = now
            elif outcome == "success":
                self._limit = min(float(self._max), self._limit + 1.0 / max(1.0, self._limit))
            self._cond.notify_all()


def _human(seconds: float) -> str:
    if seconds >= 3600:
        return f"about {seconds / 3600:.1f} hours"
    if seconds >= 60:
        return f"about {seconds / 60:.0f} minutes"
    return f"{seconds:.0f} seconds"


class ResilientProvider:
    """LLMProvider wrapper adding retry with backoff and adaptive concurrency."""

    def __init__(
        self,
        inner: LLMProvider,
        policy: Optional[RetryPolicy] = None,
        *,
        limiter: Optional[AdaptiveConcurrencyLimiter] = None,
        max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,
    ):
        self._inner = inner
        self._policy = policy or RetryPolicy()
        self._limiter = limiter or AdaptiveConcurrencyLimiter(max_concurrency)
        self._sleep = sleep
        self._rng = rng
        self._stats_lock = threading.Lock()
        self.retries = 0
        self.throttles = 0

    @property
    def inner(self) -> LLMProvider:
        return self._inner

    @property
    def limiter(self) -> AdaptiveConcurrencyLimiter:
        return self._limiter

    @property
    def provider_name(self) -> str:
        return self._inner.provider_name

    @property
    def model_name(self) -> str:
        return self._inner.model_name

    def __getattr__(self, name):
        # Provider-specific extras (base_url, health checks, ...) pass through.
        return getattr(self._inner, name)

    def _backoff(self, attempt: int, retry_after: Optional[float]) -> float:
        if retry_after is not None:
            return min(retry_after, self._policy.max_retry_after)
        delay = min(self._policy.max_delay, self._policy.base_delay * (2 ** (attempt - 1)))
        return delay * (0.5 + 0.5 * self._rng())  # jitter: spread out parallel retries

    def generate(self, prompt: str, **kwargs) -> LLMResponse:
        attempts = self._policy.max_attempts
        last_error: Optional[Exception] = None
        for attempt in range(1, attempts + 1):
            self._limiter.acquire()
            outcome = "error"
            try:
                response = self._inner.generate(prompt, **kwargs)
                outcome = "success"
                return response
            except LLMResponseError as exc:
                if exc.status_code not in RETRYABLE_STATUS_CODES:
                    raise
                if exc.retry_after is not None and exc.retry_after > self._policy.max_retry_after:
                    # A daily quota or similar: waiting it out inside one
                    # request would look like a hang. Fail now, clearly.
                    outcome = "throttled"
                    raise LLMQuotaExhaustedError(
                        f"{exc}: quota exhausted; the provider asks to wait {_human(exc.retry_after)} "
                        "before sending more requests. Try again later or raise the plan's limits.",
                        status_code=exc.status_code,
                        retry_after=exc.retry_after,
                    ) from exc
                if exc.status_code in THROTTLE_STATUS_CODES:
                    outcome = "throttled"
                last_error, delay = exc, self._backoff(attempt, exc.retry_after)
            except LLMConnectionError as exc:
                last_error, delay = exc, self._backoff(attempt, None)
            finally:
                self._limiter.release(outcome)

            with self._stats_lock:
                self.throttles += outcome == "throttled"
                if attempt < attempts:
                    self.retries += 1
            if attempt < attempts:
                self._sleep(delay)

        message = f"{last_error} (gave up after {attempts} attempts)"
        if isinstance(last_error, LLMResponseError):
            raise LLMResponseError(message, status_code=last_error.status_code) from last_error
        raise LLMConnectionError(message) from last_error
