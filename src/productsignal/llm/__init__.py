"""
LLM provider abstraction for ProductSignal.

Defines the provider contract shared by all LLM backends, the standard
response object, and provider-failure exceptions. The abstraction is
deliberately small: it submits prompts and returns raw generated text. It
knows nothing about classification, taxonomy validation, persistence,
evidence grounding, or retries — those belong to the classification pipeline.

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
    LLMResponse,
    LLMResponseError,
    LLMTimeoutError,
)
from .fake import FakeProvider
from .gemini import GeminiProvider
from .anthropic import AnthropicProvider
from .openai import OpenAIProvider

__all__ = [
    "LLMConnectionError",
    "LLMProvider",
    "LLMProviderError",
    "LLMResponse",
    "LLMResponseError",
    "LLMTimeoutError",
    "FakeProvider",
    "GeminiProvider",
    "AnthropicProvider",
    "OpenAIProvider",
    "create_provider",
]


def create_provider(config: ProviderConfig) -> LLMProvider:
    """
    Build an LLM provider from configuration.

    Raises:
        ValueError: If the configured provider name has no implementation.
    """
    if config.name == "fake":
        return FakeProvider(model=config.model)
    if config.name == "gemini":
        return GeminiProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    if config.name == "anthropic":
        return AnthropicProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    if config.name == "openai":
        return OpenAIProvider(
            model=config.model,
            base_url=config.base_url,
            timeout_seconds=config.timeout_seconds,
            api_key=config.api_key,
        )
    raise ValueError(
        f"No implementation for provider {config.name!r}; "
        f"supported providers: 'gemini', 'anthropic', 'openai', 'fake'"
    )