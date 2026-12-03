"""
LLM provider abstraction for ProductSignal.

Defines the provider contract shared by all LLM backends, the standard
response object, and provider-failure exceptions. The abstraction is
deliberately small: it submits prompts and returns raw generated text. It
knows nothing about classification, taxonomy validation, persistence or
evidence grounding. Transport retries (rate limits, overload, 5xx) and
adaptive concurrency live in one place, ResilientProvider, which
create_provider wraps around every real provider.

Providers:
    FakeProvider  — deterministic, in-memory, for tests
    GeminiProvider — cloud inference via Google Generative AI API
    AnthropicProvider — cloud inference via Anthropic API
    OpenAIProvider — cloud inference via OpenAI API
"""

import os
from ..config import ProviderConfig
from .base import (
    LLMConnectionError,
    LLMProvider,
    LLMProviderError,
    LLMQuotaExhaustedError,
    LLMResponse,
    LLMResponseError,
    LLMTimeoutError,
)
from .fake import FakeProvider
from .gemini import GeminiProvider
from .anthropic import AnthropicProvider
from .openai import OpenAIProvider
from .resilience import AdaptiveConcurrencyLimiter, ResilientProvider, RetryPolicy

__all__ = [
    "LLMConnectionError",
    "LLMProvider",
    "LLMProviderError",
    "LLMQuotaExhaustedError",
    "LLMResponse",
    "LLMResponseError",
    "LLMTimeoutError",
    "FakeProvider",
    "GeminiProvider",
    "AnthropicProvider",
    "OpenAIProvider",
    "AdaptiveConcurrencyLimiter",
    "ResilientProvider",
    "RetryPolicy",
    "create_provider",
]


def create_provider(config: ProviderConfig) -> LLMProvider:
    """
    Build an LLM provider from configuration.

    Real providers come wrapped in ResilientProvider (retry with backoff plus
    adaptive concurrency capped at config.parallel_workers); the unwrapped
    provider is available as `.inner`. FakeProvider is returned as is.

    Raises:
        ValueError: If the configured provider name has no implementation.
    """
    if config.name == "fake":
        return FakeProvider(model=config.model)
    if config.name == "gemini":
        inner = GeminiProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    elif config.name == "anthropic":
        inner = AnthropicProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    elif config.name == "openai":
        inner = OpenAIProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    else:
        inner = None
    if inner is not None:
        return ResilientProvider(inner, max_concurrency=config.parallel_workers or 8)
    raise ValueError(
        f"No implementation for provider {config.name!r}; "
        f"supported providers: 'gemini', 'anthropic', 'openai', 'fake'"
    )