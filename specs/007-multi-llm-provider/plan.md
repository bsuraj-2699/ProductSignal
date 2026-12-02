# Implementation Plan: Multi-LLM Provider Factory

**Branch**: `007-multi-llm-provider` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-multi-llm-provider/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Implement a multi-LLM provider factory that supports Google Gemini, Anthropic, and OpenAI providers with configurable model selection. The factory will replace the existing Groq provider implementation. Configuration will be driven by environment variables (.env/.env.example) and saas.yaml with environment variable interpolation. The classification service will be updated to use the new multi-provider factory. Groq provider implementation will be completely removed.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: 
- google-generativeai (Gemini)
- anthropic (Anthropic)
- openai (OpenAI)
- python-dotenv (environment variable loading)
- pydantic (configuration validation)
- pytest (testing)
- requests (HTTP client for providers not using SDKs)

**Storage**: SQLite (existing, no changes)

**Testing**: pytest (existing)

**Target Platform**: Local development (Streamlit app with SQLite backend)

**Project Type**: Single project (monolithic Streamlit app with modular internal packages)

**Performance Goals**: 
- Classification latency < 30s per request (provider dependent)
- Support batched classification (10 items per call) for throughput
- Health check latency < 5s

**Constraints**: 
- Must use existing LLMProvider protocol from base.py
- Must follow existing ProviderConfig pattern in config.py
- Must support environment variable interpolation in saas.yaml
- Must use python-dotenv for .env loading
- Must follow "Extend, Don't Rewrite" principle
- Must follow "Configuration over Code" principle
- Must remove all Groq references

**Scale/Scope**: 
- 3 providers (Gemini, Anthropic, OpenAI)
- ~10 models total across providers
- Classification service integration
- ~15 new tests minimum

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Gates Evaluation:

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Fixed Technology Stack | ✅ PASS | Multi-provider (Gemini, Anthropic, OpenAI) with configurable model selection as required by Constitution v4.0.0 |
| II. Deterministic Scoring | ✅ PASS | No changes to scoring logic - only provider backend changes |
| III. Extend, Don't Rewrite | ✅ PASS | New provider modules in existing llm/ package, config-driven, existing pipeline unchanged |
| IV. PRD as Source of Truth | ✅ PASS | saas.yaml drives provider selection, saas.yaml is single source of truth |
| V. P0-First Development | ✅ PASS | Enables AI Classification (P0 Feature 5) with multi-provider support |
| VI. Multi-LLM Provider Configuration | ✅ PASS | Core feature being implemented |

### Technology Stack Constraints Check:
- ✅ LLM Inference: Multi-provider (Gemini, Anthropic, OpenAI) with configurable model selection
- ✅ Embeddings: Local Sentence Transformers (unchanged)
- ✅ Vector Search: FAISS/ChromaDB (unchanged)
- ✅ Database: SQLite only (unchanged)
- ✅ No authentication/authorization (unchanged)
- ✅ No real-time integrations (unchanged)

### Development Workflow Check:
- ✅ Spec-Driven: This plan created via /speckit.plan
- ✅ Test-First: New provider modules require unit tests
- ✅ Configuration over Code: saas.yaml drives provider selection
- ✅ Evidence Traceability: Unchanged (classification pipeline handles this)

## Project Structure

### Documentation (this feature)

```text
specs/007-multi-llm-provider/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/           # Phase 1 output (/speckit.plan command)
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
# Option 1: Single project (DEFAULT) - ProductSignal structure
src/productsignal/
├── llm/
│   ├── __init__.py          # Factory function update + exports
│   ├── base.py              # LLMProvider protocol (unchanged)
│   ├── gemini.py            # NEW: Gemini provider implementation
│   ├── anthropic.py         # NEW: Anthropic provider implementation
│   ├── openai.py            # NEW: OpenAI provider implementation
│   ├── fake.py              # Test provider (unchanged)
│   └── groq.py              # DELETE: Groq provider (remove)
├── config.py                # ProviderConfig validation update
├── config.py                # Environment variable loading (dotenv)
├── classification/
│   └── service.py           # Update to use multi-provider factory
├── app/
│   └── pages/
│       └── 3_AI_Classification.py  # Update to use multi-provider factory
├── db/
│   └── connection.py        # Add dotenv loading at startup
config/
└── vibes/
    └── saas.yaml            # Provider config update

tests/
├── unit/llm/
│   ├── test_gemini_provider.py      # NEW: Gemini provider tests
│   ├── test_anthropic_provider.py   # NEW: Anthropic provider tests
│   ├── test_openai_provider.py      # NEW: OpenAI provider tests
│   ├── test_provider_factory.py     # NEW: Factory tests
│   └── test_provider_config.py      # Update: validate "gemini", "anthropic", "openai"
├── test_llm_provider.py             # Update: replace Groq with new providers
├── test_config_vibe.py              # Update: provider config tests
└── test_classification_service.py   # Update: test with new providers

config/
└── vibes/
    └── saas.yaml            # Provider config update

.env                         # User configuration (not in repo)
.env.example                 # Template with all LLM vars
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New provider implementations in existing `llm/` package follows existing pattern (`fake.py`, `groq.py`). Factory function in `__init__.py` follows existing pattern.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| None | N/A | All gates pass |

---

## Phase 0: Research

### Research Tasks

1. **Gemini API Integration**: Verify Google Generative AI SDK usage, API format, model names, authentication, rate limits, and error handling
2. **Anthropic API Integration**: Verify Anthropic SDK usage, messages API format, model names, authentication, rate limits, and error handling
3. **OpenAI API Integration**: Verify OpenAI SDK usage, chat completions API format, model names, authentication, rate limits, and error handling
4. **Environment Variable Loading**: Verify python-dotenv integration patterns, .env.example patterns, loading at startup
4. **Environment Variable Interpolation in YAML**: Verify pydantic/env interpolation patterns in saas.yaml
5. **Groq Removal Impact**: Identify all Groq references to remove
6. **Provider Factory Pattern**: Confirm factory function pattern in llm/__init__.py
7. **Configuration Interpolation**: Verify pydantic BaseSettings/env interpolation in saas.yaml
8. **Test Strategy**: Determine test approach for multi-provider (stub servers, mocking, integration)

### Research Findings (to be consolidated in research.md)

*This section will be filled after research agents complete their tasks.*

---

## Phase 1: Design & Contracts

### Data Model (data-model.md)

**Entities**:

1. **ProviderConfig** (Extended)
   - Source: `src/productsignal/config.py`
   - Fields:
     - name: Literal["gemini", "anthropic", "openai", "fake"] — provider identifier
     - model: str — model name (e.g., "gemini-1.5-pro", "claude-3-5-sonnet-20241022", "gpt-4o")
     - base_url: str — API base URL (default per provider)
     - timeout_seconds: float — per-request timeout (default: 30.0)
     - temperature: float — generation temperature (default: 0.1)
     - api_key_env: str — environment variable name for API key
   - Validation Rules:
     - name must be one of: "gemini", "anthropic", "openai", "fake"
     - model must be non-empty
     - base_url must be http:// or https:// URL
     - timeout_seconds > 0, ≤ 300
     - api_key_env must be non-empty
   - api_key Property: Reads from environment variable specified by api_key_env, raises ValueError if not set

2. **GeminiProvider** (New)
   - Source: `src/productsignal/llm/gemini.py` (new)
   - Implements: LLMProvider protocol
   - Fields: _base_url, _model, _timeout_seconds, _api_key
   - Properties: provider_name="gemini", model_name, base_url
   - Methods: generate(), health_check()
   - API: Google Generative AI (google-generativeai SDK or REST)
   - Models: gemini-1.5-pro, gemini-1.5-flash, gemini-2.0-flash
   - Auth: Bearer token via GEMINI_API_KEY

3. **AnthropicProvider** (New)
   - Source: `src/productsignal/llm/anthropic.py` (new)
   - Implements: LLMProvider protocol
   - Fields: _base_url, _model, _timeout_seconds, _api_key
   - Properties: provider_name="anthropic", model_name, base_url
   - Methods: generate(), health_check()
   - API: Anthropic Messages API (anthropic SDK)
   - Models: claude-3-5-sonnet-20241022, claude-3-5-haiku-20241022, claude-3-opus-20240229
   - Auth: Bearer token via ANTHROPIC_API_KEY

4. **OpenAIProvider** (New)
   - Source: `src/productsignal/llm/openai.py` (new)
   - Implements: LLMProvider protocol
   - Fields: _base_url, _model, _timeout_seconds, _api_key
   - Properties: provider_name="openai", model_name, base_url
   - Methods: generate(), health_check()
   - API: OpenAI Chat Completions (openai SDK)
   - Models: gpt-4o, gpt-4o-mini, gpt-4-turbo
   - Auth: Bearer token via OPENAI_API_KEY

5. **ProviderConfig** (Extended)
   - Source: `src/productsignal/config.py`
   - Extended validation: name ∈ {"gemini", "anthropic", "openai", "fake"}
   - Default base_url per provider
   - Default api_key_env per provider

5. **LLMResponse** (Existing, Reused)
   - Source: `src/productsignal/llm/base.py`
   - Fields: text, provider, model, duration_seconds, metadata

---

### Contracts

**Internal Interface**: LLMProvider protocol (unchanged)
- `generate(prompt, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
- `provider_name` property
- `model_name` property
- `base_url` property
- `health_check(timeout_seconds=None) -> bool`

**Configuration Contract**: saas.yaml provider section
```yaml
llm:
  provider: ${LLM_PROVIDER}  # gemini, anthropic, openai
  model: ${LLM_MODEL}
  base_url: ${LLM_BASE_URL}
  timeout_seconds: ${LLM_TIMEOUT_SECONDS}
  temperature: ${LLM_TEMPERATURE}
  api_key_env: ${LLM_API_KEY_ENV}
```

**Provider-Specific Contracts**:

**Gemini API Contract**:
- Base URL: https://generativelanguage.googleapis.com/v1beta
- Endpoint: /models/{model}:generateContent
- Auth: Bearer token via Authorization header
- Request format: {contents, generationConfig, safetySettings}
- Response format: {candidates: [{content: {parts: [{text}]}}]}

**Anthropic API Contract**:
- Base URL: https://api.anthropic.com/v1
- Endpoint: /messages
- Auth: Bearer token via x-api-key header
- Request format: {model, messages, max_tokens, temperature}
- Response format: {content: [{text}], model, usage}

**OpenAI API Contract**:
- Base URL: https://api.openai.com/v1
- Endpoint: /chat/completions
- Auth: Bearer token via Authorization header
- Request format: {model, messages, temperature, stream}
- Response format: {choices: [{message: {content}}], model, usage}

**Configuration Contract**: ProviderConfig
```python
ProviderConfig:
  name: Literal["gemini", "anthropic", "openai", "fake"]
  model: str (min_length=1)
  base_url: str (default per provider, must be http/https)
  timeout_seconds: float (default=30.0, gt=0, le=300)
  temperature: float (default=0.1, ge=0.0, le=2.0)
  api_key_env: str (default per provider, min_length=1)
```

---

### Quickstart Guide (quickstart.md)

**Prerequisites**:
- API keys for at least one provider:
  - Gemini: https://aistudio.google.com/app/apikey
  - Anthropic: https://console.anthropic.com/
  - OpenAI: https://platform.openai.com/api-keys
- Python 3.12+
- Dependencies installed: `pip install -e .`

**Configuration Steps**:

1. **Copy .env.example to .env**:
   ```bash
   cp .env.example .env
   ```

2. **Edit .env with your provider and API key**:
   ```bash
   # Option 1: Explicit provider (recommended)
   LLM_PROVIDER=gemini
   LLM_MODEL=gemini-1.5-pro
   GEMINI_API_KEY=your-key-here
   
   # Option 2: Let system auto-detect (priority: Gemini > Anthropic > OpenAI)
   # GEMINI_API_KEY=your-key-here
   # ANTHROPIC_API_KEY=your-key-here
   # OPENAI_API_KEY=your-key-here
   ```

3. **Update saas.yaml** (optional - env vars take precedence):
   ```yaml
   llm:
     provider: ${LLM_PROVIDER}
     model: ${LLM_MODEL}
     base_url: ${LLM_BASE_URL}
     timeout_seconds: ${LLM_TIMEOUT_SECONDS}
     temperature: ${LLM_TEMPERATURE}
     api_key_env: ${LLM_API_KEY_ENV}
   ```

4. **Run the application**:
   ```bash
   streamlit run src/productsignal/app/Home.py
   ```

5. **Navigate to AI Classification page** and click "Start Classification"

**Validation Steps**:
1. Verify provider initializes correctly (health check passes)
2. Run classification on sample feedback
3. Verify classifications include provider name in results
4. Switch provider by changing LLM_PROVIDER and restart

**Expected Outcomes**:
- Classifications created with provider field set correctly
- No Groq references in logs or config
- All three providers work interchangeably

---

## Phase 2: Task Breakdown (for /speckit.tasks)

*This section will be generated by the `/speckit.tasks` command based on this plan.*

### Implementation Tasks (preview):
1. Create `src/productsignal/llm/gemini.py` - Gemini provider implementation
2. Create `src/productsignal/llm/anthropic.py` - Anthropic provider implementation
3. Create `src/productsignal/llm/openai.py` - OpenAI provider implementation
4. Update `config/vibes/saas.yaml` - Provider configuration with env var interpolation
5. Update `src/productsignal/config.py` - ProviderConfig validation for new providers
6. Update `src/productsignal/llm/__init__.py` - Factory function and exports
7. Delete `src/productsignal/llm/groq.py` - Remove Groq provider
8. Update `src/productsignal/classification/service.py` - Use multi-provider factory
8. Update `src/productsignal/app/pages/3_AI_Classification.py` - Use multi-provider factory
9. Update `src/productsignal/db/connection.py` - Load .env at startup
10. Create `tests/unit/llm/test_gemini_provider.py` - Unit tests for Gemini
10. Create `tests/unit/llm/test_anthropic_provider.py` - Unit tests for Anthropic
11. Create `tests/unit/llm/test_openai_provider.py` - Unit tests for OpenAI
11. Create `tests/unit/llm/test_provider_factory.py` - Factory tests
12. Update `tests/unit/llm/test_provider_config.py` - Validate new providers
12. Update `tests/test_llm_provider.py` - Replace Groq tests with new providers
12. Update `tests/test_config_vibe.py` - Provider config tests
13. Update `tests/test_classification_service.py` - Test with new providers
14. Update `.env.example` - Add all LLM configuration variables
15. Update `.env` - Add user's API keys
16. Update documentation - Multi-provider setup guide
17. Run full test suite - Verify 483+ tests pass