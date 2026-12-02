"""
LLM Provider Contract for ProductSignal.

This defines the interface contract that all LLM providers must implement.
The contract is enforced by the LLMProvider Protocol in base.py.
"""

from typing import Optional, Dict, Any
from dataclasses import dataclass
from typing import Protocol

# =============================================================================
# LLMResponse - Standard response object for all providers
# =============================================================================

@dataclass
class LLMResponse:
    """Standard response from any LLM provider."""
    text: str                    # Generated text content
    provider: str                # Provider identity ("groq", "fake")
    model: str                   # Model name as reported by provider
    duration_seconds: Optional[float] = None  # Client-side latency
    metadata: Dict[str, Any] = None           # Full provider response for debugging
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


# =============================================================================
# LLMProvider Protocol - Interface all providers must implement
# =============================================================================

class LLMProvider(Protocol):
    """Contract every LLM backend must satisfy."""
    
    @property
    def provider_name(self) -> str:
        """Provider identity (e.g. 'groq', 'fake')."""
        ...
    
    @property
    def model_name(self) -> str:
        """Model identity as configured for this provider."""
        ...
    
    @property
    def base_url(self) -> str:
        """API base URL."""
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


# =============================================================================
# Exception Hierarchy - Standard errors across all providers
# =============================================================================

class LLMProviderError(Exception):
    """Base exception for all LLM provider failures."""
    pass

class LLMConnectionError(LLMProviderError):
    """Raised when the endpoint cannot be reached."""
    pass

class LLMTimeoutError(LLMProviderError):
    """Raised when the request exceeds its timeout."""
    pass

class LLMResponseError(LLMProviderError):
    """Raised for HTTP error status or malformed API payload."""
    pass


# =============================================================================
# Groq API Contract (Provider-Specific)
# =============================================================================

GROQ_API_CONTRACT = {
    "base_url": "https://api.groq.com/openai/v1",
    "endpoint": "/chat/completions",
    "method": "POST",
    "auth": "Bearer token via Authorization header",
    "api_key_env": "GROQ_API_KEY",
    "default_model": "gpt-oss-120b",
    "request_format": {
        "model": "string (required)",
        "messages": "array of {role, content} (required)",
        "temperature": "number (optional, default 0.1)",
        "stream": "boolean (optional, default false)",
        "max_tokens": "integer (optional)",
        "top_p": "number (optional)",
        "stop": "string or array (optional)"
    },
    "response_format": {
        "id": "string",
        "object": "chat.completion",
        "created": "integer (unix timestamp)",
        "model": "string",
        "choices": [
            {
                "index": "integer",
                "message": {
                    "role": "assistant",
                    "content": "string"
                },
                "finish_reason": "string (stop, length, etc.)"
            }
        ],
        "usage": {
            "prompt_tokens": "integer",
            "completion_tokens": "integer",
            "total_tokens": "integer"
        }
    },
    "error_codes": {
        400: "Bad Request - invalid parameters",
        401: "Unauthorized - invalid API key",
        429: "Too Many Requests - rate limited (includes retry-after header)",
        500: "Internal Server Error",
        502: "Bad Gateway",
        503: "Service Unavailable"
    },
    "rate_limits": {
        "free_tier": {
            "rpm": 30,
            "tpm": 6000
        }
    }
}


# =============================================================================
# ProviderConfig Contract (Configuration)
# =============================================================================

PROVIDER_CONFIG_CONTRACT = {
    "provider": {
        "name": {
            "type": "literal",
            "allowed": ["groq", "fake"],
            "description": "LLM backend to use for classification"
        },
        "model": {
            "type": "string",
            "min_length": 1,
            "description": "Model name as known by the provider"
        },
        "base_url": {
            "type": "string",
            "default": "https://api.groq.com/openai/v1",
            "pattern": "^https?://",
            "description": "API base URL"
        },
        "timeout_seconds": {
            "type": "float",
            "default": 30.0,
            "minimum": 0.1,
            "maximum": 300,
            "description": "Per-request timeout in seconds"
        },
        "api_key_env": {
            "type": "string",
            "default": "GROQ_API_KEY",
            "min_length": 1,
            "description": "Environment variable name for API key"
        }
    }
}