# Research: Grok Cloud Provider Configuration

**Feature**: Grok Cloud Provider Configuration (specs/004-grok-cloud-provider/)
**Date**: 2026-11-27

---

## 1. Grok Cloud API Model Names

### Decision: Support "gpt-4o" and "grok-3" as primary models

### Rationale:
- xAI's Grok Cloud API provides access to both GPT models (via partnership) and native Grok models
- "gpt-4o" is the flagship OpenAI model available via xAI's API gateway
- "grok-3" is xAI's flagship native model (when available)
- Model names should be configurable in saas.yaml to allow flexibility

### Alternatives Considered:
| Option | Pros | Cons | Verdict |
|--------|------|------|---------|
| Hardcode "gpt-4o" | Simple | Inflexible, can't switch models | Rejected |
| Support only "grok-3" | Native model | May not be available yet | Rejected |
| Configurable model name | Flexible, future-proof | Slight complexity | **Selected** |

---

## 2. Grok Cloud API Authentication Format

### Decision: Standard Bearer token in Authorization header

### Rationale:
- xAI API uses OpenAI-compatible authentication
- Authorization header: `Authorization: Bearer ${GROK_API_KEY}`
- API key sourced from `GROK_API_KEY` environment variable
- No custom authentication headers needed

### Alternatives Considered:
| Option | Pros | Cons | Verdict |
|--------|------|------|---------|
| API key in query string | Simple | Security risk (logs) | Rejected |
| Custom header | Explicit | Non-standard | Rejected |
| Bearer token | Standard, secure, OpenAI-compatible | None | **Selected** |

---

## 3. Grok Cloud API Rate Limits and Quotas

### Decision: Use existing retry logic (max_retries=3) with exponential backoff

### Rationale:
- xAI API has rate limits (exact limits TBD, typical for LLM APIs)
- Existing `max_retries=3` in saas.yaml classification config is sufficient
- Add exponential backoff (1s, 2s, 4s) for rate limit errors (HTTP 429)
- Respect `Retry-After` header if present

### Alternatives Considered:
| Option | Pros | Cons | Verdict |
|--------|------|------|---------|
| No retry logic | Simple | Fails on transient errors | Rejected |
| Fixed delay retry | Simple | Doesn't adapt to rate limits | Rejected |
| Exponential backoff with jitter | Handles rate limits gracefully | Slight complexity | **Selected** |

---

## 4. Grok Cloud API Response Format

### Decision: OpenAI-compatible response format

### Rationale:
- xAI API uses OpenAI-compatible format for chat completions
- Response structure: `{ "choices": [{ "message": { "content": "..." } }] }`
- Existing parsing logic in `classification/service.py` expects this format
- No changes needed to response parsing logic

### Verification:
- Request format: `POST /v1/chat/completions` with `{ model, messages, temperature, ... }`
- Response format: `{ id, object, created, model, choices: [{ index, message: { role, content }, finish_reason }], usage }`
- Existing `LLMResponse` and parsing logic compatible

---

## 5. Environment Variable Loading Best Practice

### Decision: Use pydantic-settings with `BaseSettings` for env var loading

### Rationale:
- Project already uses `pydantic-settings==2.16.3`
- `BaseSettings` automatically loads from environment variables
- Type validation and default values supported
- Consistent with existing `ProviderConfig` in `config.py`

### Implementation Pattern:
```python
class GrokProviderConfig(BaseSettings):
    name: Literal["grok"] = "grok"
    model: str = "gpt-4o"
    base_url: str = "https://api.x.ai/v1"
    timeout_seconds: float = 30.0
    api_key_env: str = "GROK_API_KEY"
    
    @property
    def api_key(self) -> str:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ValueError(f"{self.api_key_env} environment variable not set")
        return key
    
    class Config:
        env_prefix = "GROK_"
        extra = "ignore"
```

---

## Summary of Decisions

| Topic | Decision | Key Reason |
|-------|----------|------------|
| Model Names | Configurable ("gpt-4o", "grok-3") | Flexibility, future-proof |
| Authentication | Bearer token (OpenAI-compatible) | Standard, secure, compatible |
| Rate Limits | Exponential backoff with retry logic | Handles rate limits gracefully |
| Response Format | OpenAI-compatible | No parsing changes needed |
| Env Var Loading | pydantic-settings BaseSettings | Consistent with existing code |

---

## Next Steps

Proceed to Phase 1: Create `data-model.md`, `contracts/`, and `quickstart.md`.