# Contract: GrokCloudProvider

**Feature**: Grok Cloud Provider Configuration  
**Protocol**: Python class implementing LLMProvider protocol  
**Purpose**: Grok Cloud (xAI) LLM provider implementation with OpenAI-compatible API

---

## Interface

```python
from typing import Optional, Dict, Any
from dataclasses import dataclass
from productsignal.llm.base import LLMProvider, LLMResponse, LLMProviderError, LLMTimeoutError, LLMConnectionError, LLMResponseError
from productsignal.config import ProviderConfig


@dataclass(frozen=True)
class GrokProviderConfig:
    """Configuration for Grok Cloud provider."""
    model: str
    base_url: str = "https://api.x.ai/v1"
    timeout_seconds: float = 30.0
    api_key: str = ""  # Set from environment variable


class GrokCloudProvider:
    """Grok Cloud (xAI) LLM provider with OpenAI-compatible API.
    
    Uses the OpenAI-compatible chat completions endpoint at https://api.x.ai/v1.
    Supports models like gpt-4o, grok-3, grok-2, etc.
    """
    
    def __init__(
        self,
        *,
        model: str,
        base_url: str = "https://api.x.ai/v1",
        timeout_seconds: float = 30.0,
        api_key: Optional[str] = None,
    ):
        """Initialize Grok Cloud provider.
        
        Args:
            model: Model name (e.g., "gpt-4o", "grok-3")
            base_url: API base URL (default: https://api.x.ai/v1)
            timeout_seconds: Request timeout in seconds
            api_key: API key (if not provided, reads from GROK_API_KEY env var)
            
        Raises:
            ValueError: If API key is not provided and GROK_API_KEY not set
        """
        if not model or not model.strip():
            raise ValueError("Model name cannot be empty")
        
        if not base_url or not base_url.strip():
            raise ValueError("Base URL cannot be empty")
        
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")
        
        self._model = model.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        
        # Resolve API key
        if api_key is not None and api_key.strip():
            self._api_key = api_key.strip()
        else:
            import os
            api_key = os.environ.get("GROK_API_KEY")
            if not api_key:
                raise ValueError(
                    "GROK_API_KEY environment variable not set. "
                    "Please set GROK_API_KEY in your environment."
                )
            self._api_key = api_key.strip()
    
    @property
    def provider_name(self) -> str:
        """Provider identifier."""
        return "grok"
    
    @property
    def model_name(self) -> str:
        """Model name as configured."""
        return self._model
    
    def generate(
        self,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout_seconds: Optional[float] = None,
    ) -> LLMResponse:
        """Generate a completion from Grok Cloud API.
        
        Args:
            prompt: User prompt text
            system_prompt: Optional system prompt
            temperature: Sampling temperature (0.0-2.0)
            timeout_seconds: Override default timeout
            
        Returns:
            LLMResponse with generated text and metadata
            
        Raises:
            LLMConnectionError: If API endpoint unreachable
            LLMTimeoutError: If request times out
            LLMResponseError: If API returns error response
            LLMProviderError: For other provider errors
        """
        # Implementation uses OpenAI-compatible chat completions API
        # POST https://api.x.ai/v1/chat/completions
        # Authorization: Bearer {api_key}
        # Content-Type: application/json
        # Body: { model, messages, temperature, ... }
        pass
```

---

## Request/Response Format

### Request (OpenAI-compatible)

```json
POST https://api.x.ai/v1/chat/completions
Authorization: Bearer {GROK_API_KEY}
Content-Type: application/json

{
  "model": "gpt-4o",
  "messages": [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Classify this feedback..."}
  ],
  "temperature": 0.1,
  "max_tokens": 2000
}
```

### Response (OpenAI-compatible)

```json
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "gpt-4o",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "{\"primary_category\": \"performance_speed\", \"sentiment\": \"negative\", ...}"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 150,
    "completion_tokens": 200,
    "total_tokens": 350
  }
}
```

---

## Error Handling

| HTTP Status | Error Type | Handling |
|-------------|------------|----------|
| 401 | Unauthorized | Raise `LLMResponseError` with auth error message |
| 429 | Rate Limited | Retry with exponential backoff (respect `Retry-After` header) |
| 400 | Bad Request | Raise `LLMResponseError` with details |
| 500+ | Server Error | Retry with exponential backoff (max_retries=3) |
| Timeout | Timeout | Raise `LLMTimeoutError` |
| Connection Error | Network | Raise `LLMConnectionError` |

---

## Configuration Mapping (saas.yaml → Provider)

```yaml
# saas.yaml
provider:
  name: "grok"
  model: "gpt-4o"
  base_url: "https://api.x.ai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROK_API_KEY"
```

```python
# Maps to:
config = ProviderConfig(
    name="grok",
    model="gpt-4o",
    base_url="https://api.x.ai/v1",
    timeout_seconds=30.0,
    api_key_env="GROK_API_KEY"
)

# Creates provider:
provider = GrokCloudProvider(
    model=config.model,
    base_url=config.base_url,
    timeout_seconds=config.timeout_seconds
    # api_key auto-loaded from os.environ[config.api_key_env]
)
```

---

## Testing Contract

### Unit Test Requirements

```python
# tests/unit/llm/test_grok_provider.py

def test_grok_provider_initialization_with_valid_config():
    """Test provider initializes with valid config."""
    provider = GrokCloudProvider(
        model="gpt-4o",
        base_url="https://api.x.ai/v1",
        timeout_seconds=30.0,
        api_key="test-key"
    )
    assert provider.provider_name == "grok"
    assert provider.model_name == "gpt-4o"

def test_grok_provider_initialization_missing_api_key(monkeypatch):
    """Test provider raises error when API key missing."""
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROK_API_KEY environment variable not set"):
        GrokCloudProvider(model="gpt-4o")

def test_grok_provider_generate_mock(mock_httpx):
    """Test generate with mocked HTTP response."""
    provider = GrokCloudProvider(model="gpt-4o", api_key="test-key")
    # Mock httpx.post to return fake response
    # Verify request format, headers, body
    # Verify response parsing
    pass

def test_grok_provider_retry_on_rate_limit(mock_httpx):
    """Test retry logic on 429 status."""
    # Mock 429 then 200
    # Verify retry with backoff
    pass

def test_grok_provider_invalid_model():
    """Test provider rejects empty model name."""
    with pytest.raises(ValueError, match="Model name cannot be empty"):
        GrokCloudProvider(model="", api_key="test")
```