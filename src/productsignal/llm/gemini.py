"""
Gemini LLM provider for ProductSignal.

Cloud inference via Google Generative AI REST API.
All HTTP handling is isolated here; the rest of the application only sees
LLMResponse objects and the LLMProviderError hierarchy.
"""

import os
import re
import time
from typing import Optional

import requests

from .base import (
    LLMConnectionError,
    LLMProviderError,
    LLMResponse,
    LLMResponseError,
    LLMTimeoutError,
    parse_retry_after,
)


def _retry_delay_from_body(response) -> Optional[float]:
    """Gemini reports how long to wait in the error body (google.rpc.RetryInfo
    "retryDelay": "37s"), not in a Retry-After header."""
    try:
        details = response.json().get("error", {}).get("details", [])
    except (ValueError, AttributeError):
        return None
    for detail in details if isinstance(details, list) else []:
        if isinstance(detail, dict) and str(detail.get("@type", "")).endswith("RetryInfo"):
            match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)s\s*", str(detail.get("retryDelay", "")))
            if match:
                return float(match.group(1))
    return None


class GeminiProvider:
    """LLM provider backed by Google Generative AI REST API."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 30.0,
        api_key: Optional[str] = None,
        response_mime_type: Optional[str] = "application/json",
    ):
        """
        response_mime_type: sent as generationConfig.responseMimeType. Every
        ProductSignal caller expects a bare JSON object, and without it Gemini
        models (e.g. gemini-3.5-flash-lite) wrap JSON in a ```json fence.
        Pass None for free-text output.
        """
        if not model or not str(model).strip():
            raise ValueError("GeminiProvider requires a non-empty model name")
        if not base_url or not str(base_url).strip():
            raise ValueError("GeminiProvider requires a non-empty base_url")
        if timeout_seconds is None or timeout_seconds <= 0:
            raise ValueError("GeminiProvider timeout_seconds must be positive")

        self._base_url = str(base_url).rstrip("/")
        self._model_name = str(model).strip()
        self._timeout_seconds = float(timeout_seconds)
        self._response_mime_type = response_mime_type

        # Resolve API key: explicit parameter > environment variable
        if api_key is not None:
            if not api_key.strip():
                raise ValueError("GeminiProvider requires a non-empty api_key")
            self._api_key = api_key.strip()
        else:
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                raise ValueError(
                    "GEMINI_API_KEY environment variable not set. "
                    "Please set GEMINI_API_KEY in your environment."
                )
            self._api_key = api_key.strip()

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def base_url(self) -> str:
        return self._base_url

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout_seconds: Optional[float] = None,
    ) -> LLMResponse:
        """
        Submit one inference request to Gemini API and return the raw generated text.

        Uses Google Generative AI REST API.

        Args:
            prompt: The user prompt text.
            system_prompt: Optional system-level instruction.
            temperature: Optional per-request generation temperature override.
            timeout_seconds: Optional per-request timeout override.

        Returns:
            An LLMResponse; raw text is passed through unmodified.

        Raises:
            LLMConnectionError: The endpoint could not be reached.
            LLMTimeoutError: The request exceeded its timeout.
            LLMResponseError: HTTP error status or malformed API payload.
            LLMProviderError: Any other provider failure.
        """
        # Prepare contents
        contents = [{"role": "user", "parts": [{"text": prompt}]}]
        
        # Prepare system instruction if provided
        system_instruction = None
        if system_prompt is not None:
            system_instruction = {"parts": [{"text": system_prompt}]}

        # Build request payload
        payload = {
            "contents": contents,
        }
        if system_instruction is not None:
            payload["systemInstruction"] = system_instruction
        generation_config = {}
        if self._response_mime_type:
            generation_config["responseMimeType"] = self._response_mime_type
        if temperature is not None:
            generation_config["temperature"] = temperature
        if generation_config:
            payload["generationConfig"] = generation_config

        timeout = self._timeout_seconds if timeout_seconds is None else timeout_seconds

        headers = {
            "Content-Type": "application/json",
        }

        started = time.perf_counter()
        
        try:
            response = requests.post(
                f"{self._base_url}/models/{self._model_name}:generateContent?key={self._api_key}",
                json=payload,
                headers=headers,
                timeout=timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise LLMTimeoutError(
                f"Gemini request timed out after {timeout}s"
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise LLMConnectionError(
                f"Could not connect to Gemini at {self._base_url}"
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise LLMProviderError(
                f"Gemini request failed: {type(exc).__name__}"
            ) from exc

        if response.status_code != 200:
            # Single attempt: ResilientProvider retries 429/5xx using these.
            raise LLMResponseError(
                f"Gemini returned HTTP {response.status_code}",
                status_code=response.status_code,
                retry_after=parse_retry_after(response.headers.get("retry-after"))
                or _retry_delay_from_body(response),
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMResponseError(
                "Gemini returned a response that is not valid JSON"
            ) from exc

        if not isinstance(data, dict) or not isinstance(data.get("candidates"), list) or not data["candidates"]:
            raise LLMResponseError(
                "Gemini response is missing 'candidates' array"
            )

        choice = data["candidates"][0]
        if not isinstance(choice, dict) or not isinstance(choice.get("content"), dict):
            raise LLMResponseError(
                "Gemini response is missing 'content' in candidates[0]"
            )

        message = choice["content"]
        if not isinstance(message.get("parts"), list) or not message["parts"]:
            raise LLMResponseError(
                "Gemini response is missing 'parts' in content"
            )

        # Extract text from parts
        text_parts = []
        for part in message["parts"]:
            if isinstance(part, dict) and "text" in part:
                text_value = part["text"]
                if not isinstance(text_value, str):
                    raise LLMResponseError(
                        "Gemini response has non-string text in parts"
                    )
                text_parts.append(text_value)

        text = "".join(text_parts)

        # Extract finish reason
        finish_reason = choice.get("finishReason", "STOP")

        duration = time.perf_counter() - started
        return LLMResponse(
            text=text,
            provider=self.provider_name,
            model=data.get("modelVersion") or self._model_name,
            duration_seconds=duration,
            metadata={
                "candidates": data.get("candidates", []),
                "finishReason": finish_reason,
                "usageMetadata": data.get("usageMetadata"),
            },
        )

    def health_check(self, timeout_seconds: Optional[float] = None) -> bool:
        """
        Check if Gemini API is reachable and API key is valid.

        Uses GET /models to verify connectivity.
        
        Args:
            timeout_seconds: Optional timeout override.
            
        Returns:
            True if API is reachable and key is valid.
            
        Raises:
            LLMConnectionError: Cannot reach Gemini API.
            LLMTimeoutError: Request timed out.
            LLMResponseError: Invalid API key or other HTTP error.
        """
        timeout = self._timeout_seconds if timeout_seconds is None else timeout_seconds
        
        try:
            response = requests.get(
                f"{self._base_url}/models?key={self._api_key}",
                timeout=timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise LLMTimeoutError(
                f"Gemini health check timed out after {timeout}s"
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise LLMConnectionError(
                f"Could not connect to Gemini at {self._base_url}"
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise LLMProviderError(
                f"Gemini health check failed: {type(exc).__name__}"
            ) from exc
        
        if response.status_code != 200:
            raise LLMResponseError(
                f"Gemini health check returned HTTP {response.status_code}"
            )
        
        return True

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def base_url(self) -> str:
        return self._base_url