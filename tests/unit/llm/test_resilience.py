"""Tests for ResilientProvider (retry with backoff) and the adaptive concurrency limiter."""

import threading
import time

import pytest

from productsignal.llm import (
    AdaptiveConcurrencyLimiter,
    FakeProvider,
    LLMConnectionError,
    LLMResponse,
    LLMResponseError,
    LLMTimeoutError,
    ResilientProvider,
    RetryPolicy,
)


class ScriptedProvider:
    """Raises or returns the scripted outcomes in order."""

    provider_name = "scripted"
    model_name = "m"
    base_url = "http://example.invalid"

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate(self, prompt, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return LLMResponse(text=outcome, provider="scripted", model="m")


def http(status, retry_after=None):
    return LLMResponseError(f"HTTP {status}", status_code=status, retry_after=retry_after)


def wrap(inner, **policy):
    sleeps = []
    provider = ResilientProvider(inner, RetryPolicy(**policy) if policy else None, sleep=sleeps.append, rng=lambda: 1.0)
    return provider, sleeps


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 529])
def test_transient_status_is_retried(status):
    inner = ScriptedProvider([http(status), http(status), "ok"])
    provider, sleeps = wrap(inner)
    assert provider.generate("p").text == "ok"
    assert inner.calls == 3 and provider.retries == 2
    assert sleeps == [2.0, 4.0]  # exponential backoff


def test_retry_after_is_honoured():
    inner = ScriptedProvider([http(429, retry_after=9), http(503, retry_after=30), "ok"])
    provider, sleeps = wrap(inner, max_retry_after=30)
    provider.generate("p")
    assert sleeps == [9, 30]  # waits beyond the cap fail fast instead (see quota test)


def test_backoff_is_capped_and_jittered():
    inner = ScriptedProvider([http(503)] * 4 + ["ok"])
    sleeps = []
    provider = ResilientProvider(inner, RetryPolicy(base_delay=10, max_delay=25), sleep=sleeps.append, rng=lambda: 0.0)
    provider.generate("p")
    assert sleeps == [5.0, 10.0, 12.5, 12.5]  # min(max_delay, base*2^n) * (0.5..1.0)


def test_gives_up_after_max_attempts():
    inner = ScriptedProvider([http(503)] * 3)
    provider, sleeps = wrap(inner, max_attempts=3)
    with pytest.raises(LLMResponseError, match="gave up after 3 attempts") as info:
        provider.generate("p")
    assert info.value.status_code == 503 and inner.calls == 3 and len(sleeps) == 2


@pytest.mark.parametrize("error", [http(400), http(401), http(404), LLMResponseError("malformed payload"), LLMTimeoutError("slow")])
def test_non_transient_errors_are_not_retried(error):
    inner = ScriptedProvider([error])
    provider, sleeps = wrap(inner)
    with pytest.raises(type(error)):
        provider.generate("p")
    assert inner.calls == 1 and sleeps == []


def test_connection_errors_are_retried():
    inner = ScriptedProvider([LLMConnectionError("down"), "ok"])
    provider, _ = wrap(inner)
    assert provider.generate("p").text == "ok"


def test_passes_through_provider_identity_and_extras():
    provider, _ = wrap(ScriptedProvider([]))
    assert (provider.provider_name, provider.model_name, provider.base_url) == ("scripted", "m", "http://example.invalid")
    assert ResilientProvider(FakeProvider(responses=["x"])).generate("p", temperature=0.1).text == "x"


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_limiter_halves_once_per_burst_and_recovers():
    clock = FakeClock()
    limiter = AdaptiveConcurrencyLimiter(8, decrease_cooldown=2.0, clock=clock)
    for _ in range(8):
        limiter.acquire()
    for _ in range(8):  # a whole wave of in-flight requests gets 429 together
        limiter.release("throttled")
    assert limiter.limit == 4  # one halving, not eight

    clock.now = 5.0
    limiter.acquire()
    limiter.release("throttled")
    assert limiter.limit == 2

    for _ in range(40):
        limiter.acquire()
        limiter.release("success")
    assert limiter.limit == 8  # additive increase back to the cap


def test_limiter_never_goes_below_minimum():
    clock = FakeClock()
    limiter = AdaptiveConcurrencyLimiter(4, decrease_cooldown=0, clock=clock)
    for _ in range(10):
        limiter.acquire()
        limiter.release("throttled")
    assert limiter.limit == 1


def test_limiter_bounds_requests_in_flight():
    in_flight, peak, lock = 0, 0, threading.Lock()

    class Slow:
        provider_name, model_name = "slow", "m"

        def generate(self, prompt, **kwargs):
            nonlocal in_flight, peak
            with lock:
                in_flight += 1
                peak = max(peak, in_flight)
            time.sleep(0.02)
            with lock:
                in_flight -= 1
            return LLMResponse(text="ok", provider="slow", model="m")

    provider = ResilientProvider(Slow(), max_concurrency=3)
    threads = [threading.Thread(target=provider.generate, args=("p",)) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == 3


def test_wait_longer_than_cap_fails_fast_as_quota_exhausted():
    """Regression: Gemini's daily free-tier quota answers 429 with retryDelay
    ~13h; retrying with capped waits made a run look frozen for many minutes."""
    from productsignal.llm import LLMQuotaExhaustedError

    inner = ScriptedProvider([http(429, retry_after=46468)])
    provider, sleeps = wrap(inner)
    with pytest.raises(LLMQuotaExhaustedError, match="quota exhausted.*12.9 hours") as info:
        provider.generate("p")
    assert inner.calls == 1 and sleeps == [] and info.value.status_code == 429
    assert provider.limiter.limit == 4  # counted as push-back
