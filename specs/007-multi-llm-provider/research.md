# Research: Multi-LLM Provider Factory

**Feature**: Multi-LLM Provider Factory  
**Date**: 2026-11-29  
**Status**: Complete

---

## Research Tasks & Findings

### 1. Gemini API Integration

**Decision**: Use Google Generative AI SDK (`google-generativeai`) for Gemini integration.

**Rationale**: 
- Official Google SDK provides clean Python interface
- Handles authentication, retries, and error handling
- Supports both streaming and non-streaming responses
- Official support for all Gemini models

**Key Details**:
- Package: `google-generativeai`
- Base URL: `https://generativelanguage.googleapis.com/v1beta`
- Models: `gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-2.0-flash`
- Authentication: API key via `GOOGLE_API_KEY` or `GEMINI_API_KEY` environment variable
- Rate limits: 60 RPM (free tier), higher for paid tiers
- Error handling: Google API exceptions map to our LLMProviderError hierarchy

**Alternatives Considered**:
- REST API directly: More control but more boilerplate, manual retry handling
- Vertex AI: Overkill for this use case, requires GCP project setup

---

### 2. Anthropic API Integration

**Decision**: Use official Anthropic SDK (`anthropic`) for Claude integration.

**Rationale**:
- Official Anthropic SDK provides clean Python interface
- Handles authentication, retries, and error handling
- Supports messages API with system prompts
- Official support for all Claude models

**Key Details**:
- Package: `anthropic`
- Base URL: `https://api.anthropic.com/v1`
- Models: `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`
- Authentication: API key via `ANTHROPIC_API_KEY` environment variable
- Rate limits: 50 RPM (free tier), higher for paid tiers
- Uses `x-api-key` header for authentication (not Bearer token)
- Message format differs from OpenAI: uses `messages` array with `role` and `content`

**Alternatives Considered**:
- REST API directly: More control but more boilerplate
- OpenAI-compatible proxy: Not available for Anthropic

---

### 3. OpenAI API Integration

**Decision**: Use official OpenAI SDK (`openai`) for GPT integration.

**Rationale**:
- Official OpenAI SDK is mature and well-maintained
- Chat completions API is stable and well-documented
- Supports all OpenAI models including GPT-4o variants
- Built-in retry logic and error handling

**Key Details**:
- Package: `openai`
- Base URL: `https://api.openai.com/v1`
- Models: `gpt-4o`, `gpt-4o-mini`, `gpt-4-turbo`
- Authentication: API key via `OPENAI_API_KEY` environment variable
- Rate limits: Varies by model and tier
- Standard Bearer token authentication
- Chat completions endpoint: `/v1/chat/completions`

**Alternatives Considered**:
- Azure OpenAI: Separate service, not needed for MVP
- REST API directly: More boilerplate, SDK is sufficient

---

### 4. Environment Variable Loading

**Decision**: Use `python-dotenv` for .env file loading at application startup.

**Rationale**:
- Standard Python library for .env file loading
- Loads variables into `os.environ` before application code runs
- Supports `.env.example` pattern for documentation
- Loads once at application startup (in `db/connection.py` initialization)

**Implementation**:
```python
# In db/connection.py initialize_database() or similar startup function
from dotenv import load_dotenv
load_dotenv()  # Loads .env into os.environ
```

**Alternatives Considered**:
- Pydantic Settings: More complex, overkill for simple env loading
- Manual os.environ: No .env file support

---

### 5. Environment Variable Interpolation in YAML

**Decision**: Use Pydantic's field validators with environment variable interpolation in `config.py`.

**Rationale**:
- Pydantic v2 supports field validators that can read from environment
- saas.yaml can use `${VAR_NAME}` syntax for interpolation
- ProviderConfig model validates and resolves at load time

**Implementation**:
```python
# In config.py ProviderConfig model
@field_validator("base_url", mode="before")
@classmethod
def resolve_base_url(cls, v: str) -> str:
    # Replace ${VAR} with os.environ.get("VAR", v)
    return os.path.expandvars(v)
```

**Alternatives Considered**:
- Jinja2 templating: Overkill, adds dependency
- Custom YAML loader: More complex, pydantic handles validation better

---

### 6. Groq Removal Impact

**Findings**: 
- Files to remove: `src/productsignal/llm/groq.py`
- References to update: 
  - `src/productsignal/llm/__init__.py` (remove import, update factory)
  - `src/productsignal/config.py` (remove "groq" from Literal)
  - `config/vibes/saas.yaml` (remove groq config)
  - Tests: `tests/unit/llm/test_grok_provider.py` (delete), `tests/test_llm_provider.py` (update), `tests/test_config_vibe.py` (update)
  - `src/productsignal/app/pages/3_AI_Classification.py` (update health check)

**Decision**: Complete removal of all Groq references, no backward compatibility needed.

---

### 7. Provider Factory Pattern

**Decision**: Extend existing factory function in `llm/__init__.py`.

**Rationale**:
- Existing pattern in codebase (`create_provider` function)
- Simple and explicit
- Easy to test and maintain
- Follows existing codebase patterns

**Implementation**:
```python
def create_provider(config: ProviderConfig) -> LLMProvider:
    if config.name == "fake":
        return FakeProvider(model=config.model)
    if config.name == "gemini":
        return GeminiProvider(...)
    if config.name == "anthropic":
        return AnthropicProvider(...)
    if config.name == "openai":
        return OpenAIProvider(...)
    raise ValueError(f"No implementation for provider {config.name!r}; supported: 'gemini', 'anthropic', 'openai', 'fake'")
```

---

### 6. Configuration Interpolation

**Decision**: Use `os.path.expandvars()` for `${VAR}` interpolation in YAML values.

**Rationale**:
- Standard library, no new dependencies
- Works with `${VAR}` syntax in YAML
- Handled in Pydantic field validators

---

### 7. Test Strategy

**Decision**: 
- Unit tests for each provider using stub HTTP servers (like existing Groq tests)
- Integration tests for factory function with real provider configs
- Contract tests for LLMProvider protocol compliance
- Mock-based tests for classification service with fake provider
- At least 5 tests per provider (init, generate, health_check, errors, model validation)

**Tools**: 
- Existing stub server pattern in `tests/test_llm_provider.py`
- pytest fixtures for stub servers
- `monkeypatch` for environment variables

---

## Consolidated Decisions

| Topic | Decision | Rationale |
|-------|----------|-----------|
| Gemini SDK | google-generativeai | Official, maintained, feature-complete |
| Anthropic SDK | anthropic | Official, handles message format differences |
| OpenAI SDK | openai | Official, mature, well-tested |
| Env loading | python-dotenv | Standard, simple, .env.example support |
| YAML interpolation | os.path.expandvars in validators | Stdlib, no deps, works with Pydantic |
| Groq removal | Complete removal | No backward compat needed |
| Factory pattern | Extend create_provider() | Existing pattern, simple, testable |
| Test approach | Stub servers + mocking | Consistent with existing tests |
| Health check | /models endpoint (Gemini/OpenAI) /messages (Anthropic) | Provider-specific endpoints |

---

## Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| API format differences | High | High | Abstract behind LLMProvider protocol, per-provider implementation |
| Rate limit handling | Medium | Medium | Implement retry with backoff in each provider |
| Auth format differences | Medium | Medium | Per-provider auth in each implementation |
| Model availability changes | Low | Medium | Validate against known model lists at startup |
| SDK version conflicts | Low | Medium | Pin versions in pyproject.toml |
| Groq test failures | High | Low | Delete Groq tests, replace with new provider tests |