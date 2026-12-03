"""
LLM provider contract for ProductSignal.

LLMProvider is a typing.Protocol: any object with the same properties and
generate() signature is a valid provider, with no inheritance requirement.
LLMResponse is the standard result object every provider returns. Failures
are expressed through the LLMProviderError hierarchy so downstream code can
distinguish connection problems, timeouts, and bad provider responses without
knowing provider internals.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Protocol, runtime_checkable


class LLMProviderError(Exception):
    """Base class for all LLM provider failures."""


class LLMConnectionError(LLMProviderError):
    """The provider endpoint could not be reached."""


class LLMTimeoutError(LLMProviderError):
    """The provider did not answer within the configured timeout."""


class LLMResponseError(LLMProviderError):
    """The provider answered with an HTTP error or a malformed payload.

    status_code is the HTTP status when the provider answered with one, and
    retry_after the server's requested wait in seconds (Retry-After header),
    both None otherwise. They let ResilientProvider decide whether to retry.
    """

    def __init__(self, message: str = "", *, status_code: Optional[int] = None, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class LLMQuotaExhaustedError(LLMResponseError):
    """The provider asked to wait longer than is worth retrying (e.g. a
    daily quota): stop sending requests until retry_after has passed."""


def parse_retry_after(value) -> Optional[float]:
    """Seconds from a Retry-After header value (delta-seconds form only)."""
    if value is None:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


@dataclass(frozen=True)
class LLMResponse:
    """
    Standard provider response.

    `text` is the raw generated output exactly as returned by the provider —
    it is never parsed, normalized, or repaired here. Structured-output
    parsing and validation belong to the classification pipeline.
    """

    text: str
    provider: str
    model: str
    duration_seconds: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class LLMProvider(Protocol):
    """Contract every LLM backend must satisfy."""

    @property
    def provider_name(self) -> str:
        """Provider identity (e.g. 'grok', 'fake')."""
        ...

    @property
    def model_name(self) -> str:
        """Model identity as configured for this provider."""
        ...

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout_seconds: Optional[float] = None,
    ) -> LLMResponse:
        """
        Submit one inference request and return the raw generated text.

        Args:
            prompt: The user prompt text.
            system_prompt: Optional system-level instruction.
            temperature: Optional per-request generation temperature override.
            timeout_seconds: Optional per-request timeout override; the
                provider's configured timeout applies when None.

        Returns:
            An LLMResponse; raw text is passed through unmodified.

        Raises:
            LLMConnectionError: The endpoint could not be reached.
            LLMTimeoutError: The request exceeded its timeout.
            LLMResponseError: HTTP error status or malformed API payload.
            LLMProviderError: Any other provider failure.
        """
        ...
