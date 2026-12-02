# Data Model: Multi-LLM Provider Factory

**Feature**: Multi-LLM Provider Factory  
**Date**: 2026-11-29  
**Status**: Draft

---

## Entities

### 1. ProviderConfig (Extended)

**Source**: `src/productsignal/config.py`

**Description**: Configuration for LLM provider selection and parameters. Extended to support "gemini", "anthropic", "openai", and "fake" providers.

**Fields**:

| Field | Type | Required | Default | Validation |
|-------|------|----------|---------|------------|
| name | Literal["gemini", "anthropic", "openai", "fake"] | Yes | — | Must be one of the allowed providers |
| model | str | Yes | — | Non-empty string |
| base_url | str | No | Provider-specific default | Must be http:// or https:// URL |
| timeout_seconds | float | No | 30.0 | > 0, ≤ 300 |
| temperature | float | No | 0.1 | 0.0 ≤ temperature ≤ 2.0 |
| api_key_env | str | No | Provider-specific default | Non-empty string |

**Validation Rules**:
- `name` must be one of: "gemini", "anthropic", "openai", "fake"
- `model` must be non-empty after stripping whitespace
- `base_url` must start with http:// or https://, trailing slash stripped
- `timeout_seconds` must be positive and ≤ 300 seconds
- `temperature` must be between 0.0 and 2.0
- `api_key_env` must be non-empty

**api_key Property**:
- Reads from environment variable specified by `api_key_env`
- Raises ValueError if environment variable not set
- No default fallback — fails fast at initialization

---

### 2. ProviderConfig Defaults by Provider

| Provider | Default base_url | Default model | Default api_key_env |
|----------|------------------|---------------|---------------------|
| gemini | https://generativelanguage.googleapis.com/v1beta | gemini-1.5-pro | GEMINI_API_KEY |
| anthropic | https://api.anthropic.com/v1 | claude-3-5-sonnet-20241022 | ANTHROPIC_API_KEY |
| openai | https://api.openai.com/v1 | gpt-4o | OPENAI_API_KEY |
| fake | N/A (not used) | fake-model | N/A |

---

### 3. LLMProvider Protocol (Existing, Unchanged)

**Source**: `src/productsignal/llm/base.py`

**Description**: Contract every LLM backend must satisfy.

**Properties**:
| Property | Type | Description |
|----------|------|-------------|
| provider_name | str | Provider identity ("gemini", "anthropic", "openai", "fake") |
| model_name | str | Model identity as configured for this provider |
| base_url | str | API base URL |

**Methods**:

#### `generate(prompt, *, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
Submit one inference request and return the raw generated text.

**Parameters**:
- `prompt` (str): The user prompt text
- `system_prompt` (Optional[str]): Optional system-level instruction
- `temperature` (Optional[float]): Per-request generation temperature override
- `timeout_seconds` (Optional[float]): Per-request timeout override

**Returns**: `LLMResponse` with raw text passed through unmodified

**Raises**:
- `LLMConnectionError`: The endpoint could not be reached
- `LLMTimeoutError`: The request exceeded its timeout
- `LLMResponseError`: HTTP error status or malformed API payload
- `LLMProviderError`: Any other provider failure

#### `health_check(timeout_seconds=None) -> bool`
Check if the provider API is reachable and credentials are valid.

**Parameters**:
- `timeout_seconds` (Optional[float]): Optional timeout override

**Returns**: True if API is reachable and credentials valid

**Raises**:
- `LLMConnectionError`: Cannot reach provider API
- `LLMTimeoutError`: Request timed out
- `LLMResponseError`: Invalid credentials or other HTTP error

---

### 4. LLMResponse (Existing, Reused)

**Source**: `src/productsignal/llm/base.py`

**Description**: Standard response object for all LLM providers.

**Fields**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| text | str | Yes | Generated text content |
| provider | str | Yes | Provider identity ("gemini", "anthropic", "openai", "fake") |
| model | str | Yes | Model name as reported by provider |
| duration_seconds | Optional[float] | No | Client-side request latency |
| metadata | Dict[str, Any] | No | Full provider response for debugging |

---

### 5. GeminiProvider (New)

**Source**: `src/productsignal/llm/gemini.py` (new)

**Description**: LLM provider implementation for Google Gemini API.

**Implements**: `LLMProvider` protocol

**Fields** (private):
| Field | Type | Description |
|-------|------|-------------|
| _base_url | str | API base URL (e.g., "https://generativelanguage.googleapis.com/v1beta") |
| _model | str | Model name (e.g., "gemini-1.5-pro") |
| _timeout_seconds | float | Default per-request timeout |
| _api_key | str | Resolved API key (from GEMINI_API_KEY env var) |

**Properties**:

| Property | Type | Description |
|----------|------|-------------|
| provider_name | str | Returns "gemini" |
| model_name | str | Returns configured model |
| base_url | str | Returns base URL |

**Methods**:

#### `generate(prompt, *, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
Submit inference request to Gemini API.

**Request Format** (Google Generative AI SDK):
```json
{
  "contents": [{"role": "user", "parts": [{"text": "..."}]}],
  "generationConfig": {"temperature": 0.1},
  "systemInstruction": {"parts": [{"text": "..."}]}
}
```

**Response Format** (expected):
```json
{
  "candidates": [{
    "content": {"parts": [{"text": "..."}]},
    "finishReason": "STOP"
  }],
  "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 50}
}
```

**Raises**: `LLMConnectionError`, `LLMTimeoutError`, `LLMResponseError`, `LLMProviderError`

#### `health_check(timeout_seconds=None) -> bool`
Uses GET `/models` endpoint to verify API connectivity and key validity.

---

### 6. AnthropicProvider (New)

**Source**: `src/productsignal/llm/anthropic.py` (new)

**Description**: LLM provider implementation for Anthropic API.

**Implements**: `LLMProvider` protocol

**Fields** (private):
| Field | Type | Description |
|-------|------|-------------|
| _base_url | str | API base URL (e.g., "https://api.anthropic.com/v1") |
| _model | str | Model name (e.g., "claude-3-5-sonnet-20241022") |
| _timeout_seconds | float | Default per-request timeout |
| _api_key | str | Resolved API key (from ANTHROPIC_API_KEY env var) |

**Properties**:

| Property | Type | Description |
|----------|------|-------------|
| provider_name | str | Returns "anthropic" |
| model_name | str | Returns configured model |
| base_url | str | Returns base URL |

**Methods**:

#### `generate(prompt, *, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
Submit inference request to Anthropic Messages API.

**Request Format** (Anthropic SDK):
```json
{
  "model": "claude-3-5-sonnet-20241022",
  "messages": [
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."}
  ],
  "system": "system prompt...",
  "max_tokens": 4096,
  "temperature": 0.1
}
```

**Response Format** (expected):
```json
{
  "id": "msg_...",
  "type": "message",
  "role": "assistant",
  "content": [{"type": "text", "text": "..."}],
  "model": "claude-3-5-sonnet-20241022",
  "stop_reason": "end_turn",
  "usage": {"input_tokens": 100, "output_tokens": 50}
}
```

#### `health_check(timeout_seconds=None) -> bool`
Uses GET `/models` or POST `/messages` with minimal request to verify API connectivity and key validity.

---

### 7. OpenAIProvider (New)

**Source**: `src/productsignal/llm/openai.py` (new)

**Description**: LLM provider implementation for OpenAI API.

**Implements**: `LLMProvider` protocol

**Fields** (private):
| Field | Type | Description |
|-------|------|-------------|
| _base_url | str | API base URL (e.g., "https://api.openai.com/v1") |
| _model | str | Model name (e.g., "gpt-4o") |
| _timeout_seconds | float | Default per-request timeout |
| _api_key | str | Resolved API key (from OPENAI_API_KEY env var) |

**Properties**:

| Property | Type | Description |
|----------|------|-------------|
| provider_name | str | Returns "openai" |
| model_name | str | Returns configured model |
| base_url | str | Returns base URL |

**Methods**:

#### `generate(prompt, *, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
Submit inference request to OpenAI Chat Completions API.

**Request Format** (OpenAI SDK):
```json
{
  "model": "gpt-4o",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "temperature": 0.1,
  "stream": false
}
```

**Response Format** (expected):
```json
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "gpt-4o",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "..."},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
}
```

#### `health_check(timeout_seconds=None) -> bool`
Uses GET `/models` endpoint to verify API connectivity and key validity.

---

### 8. ProviderConfig (Extended) - saas.yaml Configuration

**Source**: `config/vibes/saas.yaml`

**Description**: LLM provider configuration section in vibe YAML with environment variable interpolation.

**Serialization** (YAML):
```yaml
llm:
  provider: ${LLM_PROVIDER}           # gemini, anthropic, openai, fake
  model: ${LLM_MODEL}                 # e.g., gemini-1.5-pro, claude-3-5-sonnet-20241022, gpt-4o
  base_url: ${LLM_BASE_URL}           # https://generativelanguage.googleapis.com/v1beta
  timeout_seconds: ${LLM_TIMEOUT_SECONDS}  # 30.0
  temperature: ${LLM_TEMPERATURE}     # 0.1
  api_key_env: ${LLM_API_KEY_ENV}     # GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY
```

**Environment Variable Interpolation**:
- `${VAR_NAME}` syntax resolved via `os.path.expandvars()` in Pydantic validators
- Falls back to default if env var not set and default provided
- Required env vars (API keys) validated at provider initialization

---

## State Transitions

### ProviderConfig Validation Flow

```
User Config (saas.yaml + .env)
    → ProviderConfig(**yaml)
    → Validation (Pydantic)
    → Valid Config OR ValidationError
    → create_provider(config)
    → Provider Instance
```

### Provider Initialization Flow

```
create_provider(ProviderConfig(name="gemini", ...))
    → GeminiProvider(
        base_url=config.base_url,
        model=config.model,
        timeout_seconds=config.timeout_seconds,
        api_key=config.api_key  # reads from GEMINI_API_KEY env
    )
    → Validates: non-empty model, base_url, positive timeout
    → Resolves API key from environment
    → Returns initialized provider
```

### Request Execution Flow

```
provider.generate(prompt, system_prompt, temperature, timeout)
    → Build request payload (provider-specific format)
    → POST to {base_url}/endpoint with Bearer auth
    → Handle response:
        - 200: Parse response → LLMResponse
        - 429: Retry with exponential backoff (max 3)
        - 401: LLMResponseError (auth failure)
        - 5xx: LLMResponseError (server error)
        - Timeout: LLMTimeoutError
        - Connection: LLMConnectionError
        - Invalid JSON: LLMResponseError
        - Missing fields: LLMResponseError
```

---

## Relationships

```
ProviderConfig (1) ── creates ──> (1) Provider Instance
Provider Instance (1) ── implements ──> (1) LLMProvider (protocol)
Provider Instance (1) ── returns ──> (1) LLMResponse
LLMResponse (1) ── contains ──> (1) metadata (Dict)
ProviderConfig (1) ── reads api_key from ──> (1) Environment (GEMINI_API_KEY/ANTHROPIC_API_KEY/OPENAI_API_KEY)
saas.yaml (1) ── loads ──> (1) ProviderConfig
```

---

## Serialization

**ProviderConfig** (YAML in saas.yaml):
```yaml
provider:
  name: "gemini"
  model: "gemini-1.5-pro"
  base_url: "https://generativelanguage.googleapis.com/v1beta"
  timeout_seconds: 30.0
  temperature: 0.1
  api_key_env: "GEMINI_API_KEY"
```

**LLMResponse** (internal, not persisted):
```python
LLMResponse(
    text="classification result...",
    provider="gemini",
    model="gemini-1.5-pro",
    duration_seconds=1.23,
    metadata={"id": "...", "choices": [...], "usage": {...}}
)
```

---

## Changes from Current (Groq) Model

| Aspect | Grok (Current) | Multi-Provider (New) |
|--------|----------------|----------------------|
| Provider name | "grok" | "gemini" \| "anthropic" \| "openai" \| "fake" |
| Default model | "gpt-4o" | Provider-specific (gemini-1.5-pro, claude-3-5-sonnet, gpt-4o) |
| Default base_url | "https://api.x.ai/v1" | Provider-specific defaults |
| API key env | "GROK_API_KEY" | Provider-specific (GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY) |
| Provider class | GrokCloudProvider | GeminiProvider, AnthropicProvider, OpenAIProvider |
| Endpoint path | /v1/chat/completions | Provider-specific (/models:generateContent, /messages, /chat/completions) |
| Auth header | Authorization: Bearer | Provider-specific (Bearer, x-api-key) |
| Request format | OpenAI chat completions | Provider-specific (Gemini: contents, Anthropic: messages, OpenAI: chat completions) |
| Response format | OpenAI chat completions | Provider-specific |