# Data Model: Groq Provider Implementation

**Feature**: Groq Provider Implementation  
**Date**: 2026-11-28  
**Status**: Draft

---

## Entities

### 1. ProviderConfig (Extended)

**Source**: `src/productsignal/config.py`

**Description**: Configuration for LLM provider selection and parameters. Extended to support "groq" provider.

**Fields**:

| Field | Type | Required | Default | Validation |
|-------|------|----------|---------|------------|
| name | Literal["groq", "fake"] | Yes | — | Must be "groq" or "fake" |
| model | str | Yes | — | Non-empty string |
| base_url | str | No | "https://api.groq.com/openai/v1" | Must be http:// or https:// URL |
| timeout_seconds | float | No | 30.0 | > 0, ≤ 300 |
| api_key_env | str | No | "GROQ_API_KEY" | Non-empty string |

**Validation Rules**:
- `name` must be one of: "groq", "fake" (no longer accepts "ollama")
- `model` must be non-empty after stripping whitespace
- `base_url` must start with http:// or https://, trailing slash stripped
- `timeout_seconds` must be positive and ≤ 300 seconds
- `api_key_env` must be non-empty

**api_key Property**:
- Reads from environment variable specified by `api_key_env`
- Raises ValueError if environment variable not set
- No default fallback — fails fast at initialization

---

### 2. GroqProvider (New)

**Source**: `src/productsignal/llm/groq.py` (new file)

**Description**: LLM provider implementation for Groq API (OpenAI-compatible chat completions).

**Implements**: `LLMProvider` protocol from `src/productsignal/llm/base.py`

**Fields** (private):

| Field | Type | Description |
|-------|------|-------------|
| _base_url | str | API base URL (e.g., "https://api.groq.com/openai/v1") |
| _model | str | Model name (e.g., "gpt-oss-120b") |
| _timeout_seconds | float | Default per-request timeout |
| _api_key | str | Resolved API key (from env var) |

**Properties**:

| Property | Type | Description |
|----------|------|-------------|
| provider_name | str | Returns "groq" |
| model_name | str | Returns configured model |
| base_url | str | Returns base URL |

**Methods**:

#### `generate(prompt, *, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`

**Parameters**:
- `prompt` (str): User prompt text
- `system_prompt` (Optional[str]): System-level instruction
- `temperature` (Optional[float]): Generation temperature override
- `timeout_seconds` (Optional[float]): Per-request timeout override

**Returns**: `LLMResponse` with:
- `text`: Generated content from `choices[0].message.content`
- `provider`: "groq"
- `model`: Model from response or configured model
- `duration_seconds`: Client-side latency
- `metadata`: Full API response dict (id, object, created, model, choices, usage)

**Raises**:
- `LLMConnectionError`: Network/connection failure
- `LLMTimeoutError`: Request exceeds timeout
- `LLMResponseError`: HTTP error, malformed JSON, missing fields

**Request Format**:
```json
{
  "model": "gpt-oss-120b",
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."}
  ],
  "stream": false,
  "temperature": 0.1
}
```

**Response Format** (expected):
```json
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1234567890,
  "model": "gpt-oss-120b",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "..."},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
}
```

---

### 3. LLMResponse (Existing, Reused)

**Source**: `src/productsignal/llm/base.py`

**Description**: Standard response object for all LLM providers.

**Fields**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| text | str | Yes | Generated text content |
| provider | str | Yes | Provider identity ("groq", "fake") |
| model | str | Yes | Model name as reported by provider |
| duration_seconds | Optional[float] | No | Client-side request latency |
| metadata | Dict[str, Any] | No | Full provider response for debugging |

---

## State Transitions

### ProviderConfig Validation Flow

```
User Config (saas.yaml) 
    → ProviderConfig(**yaml) 
    → Validation (Pydantic) 
    → Valid Config OR ValidationError
    → create_provider(config) 
    → Provider Instance
```

### GroqProvider Initialization Flow

```
create_provider(ProviderConfig(name="groq", ...))
    → GroqProvider(
        base_url=config.base_url,
        model=config.model,
        timeout_seconds=config.timeout_seconds,
        api_key=config.api_key  # reads from GROQ_API_KEY env
    )
    → Validates: non-empty model, base_url, positive timeout
    → Resolves API key from environment
    → Returns initialized provider
```

### Request Execution Flow

```
provider.generate(prompt, system_prompt, temperature, timeout)
    → Build messages array
    → Build payload (model, messages, stream=false, temperature?)
    → POST to {base_url}/chat/completions with Bearer auth
    → Handle response:
        - 200: Parse JSON → LLMResponse
        - 401: LLMResponseError (auth)
        - 429: LLMResponseError (rate limit)
        - 5xx: LLMResponseError (server)
        - Timeout: LLMTimeoutError
        - Connection: LLMConnectionError
        - Invalid JSON: LLMResponseError
        - Missing fields: LLMResponseError
```

---

## Relationships

```
ProviderConfig (1) ── creates ──> (1) GroqProvider
GroqProvider (1) ── implements ──> (1) LLMProvider (protocol)
GroqProvider (1) ── returns ──> (1) LLMResponse
LLMResponse (1) ── contains ──> (1) metadata (Dict)
ProviderConfig (1) ── reads api_key from ──> (1) Environment (GROQ_API_KEY)
saas.yaml (1) ── loads ──> (1) ProviderConfig
```

---

## Serialization

**ProviderConfig** (YAML in saas.yaml):
```yaml
provider:
  name: "groq"
  model: "gpt-oss-120b"
  base_url: "https://api.groq.com/openai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROK_API_KEY"
```

**LLMResponse** (internal, not persisted):
```python
LLMResponse(
    text="classification result...",
    provider="groq",
    model="gpt-oss-120b",
    duration_seconds=1.23,
    metadata={"id": "...", "choices": [...], "usage": {...}}
)
```

---

## Changes from Current (Grok) Model

| Aspect | Grok (Current) | Groq (New) |
|--------|----------------|------------|
| Provider name | "grok" | "groq" |
| Default model | "gpt-4o" | "gpt-oss-120b" |
| Default base_url | "https://api.x.ai/v1" | "https://api.groq.com/openai/v1" |
| API key env | "GROK_API_KEY" | "GROQ_API_KEY" |
| Provider class | GrokCloudProvider | GroqProvider |
| Endpoint path | /v1/chat/completions | /openai/v1/chat/completions |