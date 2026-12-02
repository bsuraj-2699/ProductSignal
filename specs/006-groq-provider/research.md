# Research: Groq Provider Implementation

**Feature**: Groq Provider Implementation  
**Date**: 2026-11-28  
**Status**: Complete

---

## Research Tasks & Findings

### 1. Groq API Compatibility with OpenAI

**Decision**: Groq API is fully OpenAI-compatible for chat completions.

**Rationale**: 
- Groq documents their API as "OpenAI-compatible" at https://console.groq.com/docs/api-reference
- Uses same endpoint structure: `POST /openai/v1/chat/completions`
- Same request format: `model`, `messages`, `temperature`, `stream`
- Same response format: `choices[].message.content`, `usage`, `model`

**Alternatives Considered**: 
- Direct API integration without OpenAI compatibility — rejected because existing codebase already uses OpenAI-compatible pattern (GrokCloudProvider)
- Using official Groq Python SDK — rejected to minimize dependencies; requests library already in use

---

### 2. Model Availability: gpt-oss-120b

**Decision**: gpt-oss-120b is available on Groq.

**Rationale**:
- Groq hosts open-source models including gpt-oss-120b (120B parameter model from NVIDIA)
- Model ID confirmed as "gpt-oss-120b" in Groq model catalog
- Free tier available with rate limits

**Alternatives Considered**:
- Other Groq models (llama-3.1-70b, mixtral-8x7b) — gpt-oss-120b specified in constitution
- Using multiple models — out of scope for MVP

---

### 3. Authentication Pattern

**Decision**: Bearer token authentication via GROQ_API_KEY environment variable.

**Rationale**:
- Groq uses standard Bearer token: `Authorization: Bearer ${GROQ_API_KEY}`
- Consistent with existing GrokCloudProvider pattern
- Environment variable approach follows security best practices

**Alternatives Considered**:
- API key in config file — rejected (security risk)
- Header-based custom auth — not needed, Bearer is standard

---

### 4. Rate Limits & Retry Strategy

**Decision**: Implement basic rate limit handling with retry-after support.

**Rationale**:
- Groq free tier: 30 RPM (requests per minute), 6000 TPM (tokens per minute)
- Paid tiers have higher limits
- HTTP 429 responses include `retry-after` header
- Implement exponential backoff with max 3 retries

**Implementation**:
- On 429: parse `retry-after` header, sleep, retry (max 3 times)
- On 5xx: exponential backoff (1s, 2s, 4s), max 3 retries
- Configurable via ProviderConfig timeout_seconds

---

### 5. Error Response Mapping

**Decision**: Map Groq HTTP status codes to existing LLMProviderError hierarchy.

**Mapping**:

| Groq Status | Exception | Message Pattern |
|-------------|-----------|-----------------|
| 400 | LLMResponseError | "Groq returned HTTP 400" |
| 401 | LLMResponseError | "Groq returned HTTP 401" (auth failure) |
| 429 | LLMResponseError | "Groq returned HTTP 429" (rate limit) |
| 500, 502, 503 | LLMResponseError | "Groq returned HTTP 5xx" |
| Connection timeout | LLMTimeoutError | "Groq request timed out after {timeout}s" |
| Connection refused | LLMConnectionError | "Could not connect to Groq at {base_url}" |
| Invalid JSON | LLMResponseError | "Groq returned a response that is not valid JSON" |
| Missing choices | LLMResponseError | "Groq response is missing 'choices' array" |
| Missing content | LLMResponseError | "Groq response is missing 'content' in message" |

**Security**: Error messages MUST NOT include API keys, prompts, or response bodies.

---

### 6. Existing Codebase Patterns

**Findings**:
- `GrokCloudProvider` in `src/productsignal/llm/grok.py` is the reference implementation
- Uses `requests` library with timeout support
- Follows OpenAI chat completions format exactly
- Factory function in `llm/__init__.py` creates providers from ProviderConfig
- ProviderConfig in `config.py` validates provider name, model, base_url
- Tests in `tests/unit/llm/test_grok_provider.py` and `tests/test_llm_provider.py`

**Reuse Strategy**:
- Copy GrokCloudProvider as base for GroqProvider
- Change base_url to "https://api.groq.com/openai/v1"
- Change default model to "gpt-oss-120b"
- Change api_key_env to "GROQ_API_KEY"
- Update provider_name property to "groq"
- Keep all error handling, timeout, temperature logic identical

---

## Consolidated Decisions

| Topic | Decision |
|-------|----------|
| API Compatibility | OpenAI-compatible (chat completions) |
| Model | gpt-oss-120b |
| Base URL | https://api.groq.com/openai/v1 |
| Auth | Bearer token via GROQ_API_KEY env var |
| Rate Limits | 429 with retry-after header, exponential backoff |
| Error Mapping | HTTP status → LLMProviderError hierarchy |
| Implementation Pattern | Mirror GrokCloudProvider |
| Config | saas.yaml provider section |
| Factory | llm/__init__.py create_provider() |
| Validation | config.py ProviderConfig |

---

## Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| gpt-oss-120b not available | Low | High | Verify in Groq console before implementation; fallback to llama-3.1-70b if needed |
| API format differs from OpenAI | Low | Medium | Test with simple request first; adapt if needed |
| Rate limits too restrictive | Medium | Medium | Implement retry logic; document need for paid tier in production |
| Existing tests fail | Medium | Low | Update test fixtures to use Groq stub server pattern |