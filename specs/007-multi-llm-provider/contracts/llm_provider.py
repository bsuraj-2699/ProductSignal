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
    provider: str                # Provider identity ("gemini", "anthropic", "openai", "fake")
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
        """Provider identity (e.g. 'gemini', 'anthropic', 'openai', 'fake')."""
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
    
    def health_check(self, timeout_seconds: Optional[float] = None) -> bool:
        """
        Check if the provider API is reachable and credentials are valid.
        
        Args:
            timeout_seconds: Optional timeout override.
            
        Returns:
            True if API is reachable and credentials are valid.
            
        Raises:
            LLMConnectionError: Cannot reach provider API.
            LLMTimeoutError: Request timed out.
            LLMResponseError: Invalid API key or other HTTP error.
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
# Provider-Specific API Contracts
# =============================================================================

# -----------------------------------------------------------------------------
# Gemini API Contract (Google Generative AI)
# -----------------------------------------------------------------------------
GEMINI_API_CONTRACT = {
    "provider": "gemini",
    "base_url": "https://generativelanguage.googleapis.com/v1beta",
    "endpoint": "/models/{model}:generateContent",
    "method": "POST",
    "auth": "Bearer token via Authorization header (Google API key)",
    "api_key_env": "GEMINI_API_KEY",
    "default_model": "gemini-1.5-pro",
    "supported_models": [
        "gemini-1.5-pro",
        "gemini-1.5-flash",
        "gemini-2.0-flash"
    ],
    "request_format": {
        "contents": "array of {role, parts: [{text}]} (required)",
        "generationConfig": "object (optional) - temperature, maxOutputTokens, etc.",
        "systemInstruction": "object (optional) - {parts: [{text}]}",
        "safetySettings": "array (optional)"
    },
    "response_format": {
        "candidates": "array of {content: {parts: [{text}]}, finishReason}",
        "usageMetadata": "object {promptTokenCount, candidatesTokenCount, totalTokenCount}"
    },
    "error_codes": {
        400: "Bad Request - invalid parameters",
        401: "Unauthorized - invalid API key",
        429: "Too Many Requests - rate limited (includes retry-after header)",
        403: "Forbidden - API not enabled or quota exceeded",
        500: "Internal Server Error",
        503: "Service Unavailable"
    },
    "rate_limits": {
        "free_tier": {"rpm": 60, "rpd": 1500},
        "paid_tier": "Higher limits, varies by model"
    }
}

# -----------------------------------------------------------------------------
# Anthropic API Contract
# -----------------------------------------------------------------------------
ANTHROPIC_API_CONTRACT = {
    "provider": "anthropic",
    "base_url": "https://api.anthropic.com/v1",
    "endpoint": "/messages",
    "method": "POST",
    "auth": "API key via x-api-key header",
    "api_key_env": "ANTHROPIC_API_KEY",
    "default_model": "claude-3-5-sonnet-20241022",
    "supported_models": [
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
        "claude-3-opus-20240229"
    ],
    "request_format": {
        "model": "string (required)",
        "messages": "array of {role, content} (required)",
        "system": "string (optional) - system prompt",
        "max_tokens": "integer (required)",
        "temperature": "number (optional, default 0.1)",
        "top_p": "number (optional)",
        "top_k": "integer (optional)",
        "stop_sequences": "array of strings (optional)"
    },
    "response_format": {
        "id": "string",
        "type": "message",
        "role": "assistant",
        "content": "array of {type: text, text: string}",
        "model": "string",
        "stop_reason": "string (end_turn, max_tokens, stop_sequence)",
        "usage": "object {input_tokens, output_tokens}"
    },
    "error_codes": {
        400: "Bad Request - invalid parameters",
        401: "Unauthorized - invalid API key",
        429: "Too Many Requests - rate limited (includes retry-after header)",
        404: "Not Found - model not found",
        500: "Internal Server Error",
        529: "Overloaded - service temporarily unavailable"
    },
    "rate_limits": {
        "free_tier": {"rpm": 50, "tpm": 40000},
        "paid_tier": "Higher limits, varies by model"
    },
    "notes": [
        "Uses x-api-key header (not Authorization Bearer)",
        "System prompt passed separately in 'system' field",
        "Messages must alternate user/assistant roles"
    ]
}

# -----------------------------------------------------------------------------
# OpenAI API Contract
# -----------------------------------------------------------------------------
OPENAI_API_CONTRACT = {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "endpoint": "/chat/completions",
    "method": "POST",
    "auth": "Bearer token via Authorization header",
    "api_key_env": "OPENAI_API_KEY",
    "default_model": "gpt-4o",
    "supported_models": [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo"
    ],
    "request_format": {
        "model": "string (required)",
        "messages": "array of {role, content} (required)",
        "temperature": "number (optional, default 0.1)",
        "top_p": "number (optional)",
        "max_tokens": "integer (optional)",
        "stream": "boolean (optional, default false)",
        "stop": "string or array (optional)",
        "presence_penalty": "number (optional)",
        "frequency_penalty": "number (optional)"
    },
    "response_format": {
        "id": "string",
        "object": "chat.completion",
        "created": "integer (unix timestamp)",
        "model": "string",
        "choices": [
            {
                "index": "integer",
                "message": {"role": "assistant", "content": "string"},
                "finish_reason": "string (stop, length, content_filter, etc.)"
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
        404: "Not Found - model not found",
        500: "Internal Server Error",
        503: "Service Unavailable"
    },
    "rate_limits": {
        "tier_1": {"rpm": 500, "tpm": 30000},
        "tier_2": {"rpm": 1000, "tpm": 60000},
        "tier_3": "Higher limits"
    }
}

# -----------------------------------------------------------------------------
# ProviderConfig Contract (Configuration)
# -----------------------------------------------------------------------------
PROVIDER_CONFIG_CONTRACT = {
    "llm": {
        "provider": {
            "type": "literal",
            "allowed": ["gemini", "anthropic", "openai", "fake"],
            "description": "LLM backend to use for classification",
            "env_var": "LLM_PROVIDER"
        },
        "model": {
            "type": "string",
            "min_length": 1,
            "description": "Model name as known by the provider",
            "env_var": "LLM_MODEL"
        },
        "base_url": {
            "type": "string",
            "default_per_provider": {
                "gemini": "https://generativelanguage.googleapis.com/v1beta",
                "anthropic": "https://api.anthropic.com/v1",
                "openai": "https://api.openai.com/v1",
                "fake": "N/A"
            },
            "pattern": "^https?://",
            "description": "API base URL",
            "env_var": "LLM_BASE_URL"
        },
        "timeout_seconds": {
            "type": "float",
            "default": 30.0,
            "minimum": 0.1,
            "maximum": 300,
            "description": "Per-request timeout in seconds",
            "env_var": "LLM_TIMEOUT_SECONDS"
        },
        "temperature": {
            "type": "float",
            "default": 0.1,
            "minimum": 0.0,
            "maximum": 2.0,
            "description": "Generation temperature",
            "env_var": "LLM_TEMPERATURE"
        },
        "api_key_env": {
            "type": "string",
            "default_per_provider": {
                "gemini": "GEMINI_API_KEY",
                "anthropic": "ANTHROPIC_API_KEY",
                "openai": "OPENAI_API_KEY",
                "fake": "FAKE_API_KEY"
            },
            "min_length": 1,
            "description": "Environment variable name for API key",
            "env_var": "LLM_API_KEY_ENV"
        }
    }
}

# -----------------------------------------------------------------------------
# Classification Result Contract (unchanged)
# -----------------------------------------------------------------------------
CLASSIFICATION_RESULT_CONTRACT = {
    "classification": {
        "feedback_id": "integer",
        "product_id": "integer",
        "primary_category": "string (from taxonomy)",
        "secondary_category": "string or null",
        "sentiment": "literal: positive, negative, neutral, mixed",
        "severity": "literal: low, medium, high, critical",
        "customer_intent": "string",
        "summary": "string",
        "confidence": "float (0-1) or null",
        "needs_review": "boolean",
        "evidence_quotes": "array of {quote: string, supports: literal[category, severity, sentiment, product_area]}",
        "classification_reasoning": "string",
        "mentioned_feature": "string or null",
        "is_actionable": "boolean",
        "classification_status": "literal: active, superseded",
        "model_version": "string",
        "model_name": "string",
        "prompt_version": "string",
        "provider": "literal: gemini, anthropic, openai, fake",
        "error_note": "string or null"
    }
}