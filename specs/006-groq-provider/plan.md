# Implementation Plan: Groq Provider Implementation

**Branch**: `006-groq-provider` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-groq-provider/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Replace the existing Grok Cloud (xAI) LLM provider with a Groq provider using the gpt-oss-120b model. The Groq API is OpenAI-compatible, so the implementation will follow the same pattern as the current GrokCloudProvider but with updated base URL (https://api.groq.com/openai/v1), model name (gpt-oss-120b), and environment variable (GROQ_API_KEY). Configuration will be driven by saas.yaml per constitutional requirements.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: 
- requests (for HTTP calls to Groq API)
- pydantic (for configuration validation)
- python-dotenv (for .env file loading)
- pytest (for testing)

**Storage**: N/A (stateless provider, no persistence)

**Testing**: pytest (unit tests in tests/unit/llm/, integration tests in tests/)

**Target Platform**: Local development (Streamlit app with SQLite backend)

**Project Type**: Single project (monolithic Streamlit app with modular internal packages)

**Performance Goals**: 
- Request latency < 30 seconds for typical classification requests
- Support configurable timeout (default 30s)
- Handle rate limits gracefully

**Constraints**: 
- Must conform to existing LLMProvider protocol
- Must not leak API keys or prompts in error messages
- Must support existing classification pipeline unchanged
- Must use environment variable for API key (no hardcoding)
- Constitution v3.0.0: Fixed Technology Stack requires Groq with gpt-oss-120b

**Scale/Scope**: 
- Single provider implementation (~200 lines)
- Configuration update in saas.yaml
- Factory function update in llm/__init__.py
- Validation update in config.py
- ~15 existing tests to update/adapt

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Gates Evaluation:

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Fixed Technology Stack | ✅ PASS | Plan uses Groq with gpt-oss-120b as required by Constitution v3.0.0 |
| II. Deterministic Scoring | ✅ PASS | No changes to scoring logic - only provider backend |
| III. Extend, Don't Rewrite | ✅ PASS | New provider module, config-driven, existing pipeline unchanged |
| IV. PRD as Source of Truth | ✅ PASS | saas.yaml drives provider selection |
| V. P0-First Development | ✅ PASS | Enables AI Classification (P0 Feature 5) |

### Technology Stack Constraints Check:
- ✅ LLM Inference: Groq API with gpt-oss-120b model
- ✅ Embeddings: Local Sentence Transformers (unchanged)
- ✅ Vector Search: FAISS/ChromaDB (unchanged)
- ✅ Database: SQLite only (unchanged)
- ✅ No authentication/authorization (unchanged)
- ✅ No real-time integrations (unchanged)

### Development Workflow Check:
- ✅ Spec-Driven: This plan created via /speckit.plan
- ✅ Test-First: New provider requires unit tests
- ✅ Configuration over Code: saas.yaml drives config
- ✅ Evidence Traceability: Unchanged (classification pipeline handles this)

## Project Structure

### Documentation (this feature)

```text
specs/006-groq-provider/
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
│   ├── __init__.py          # Factory function update
│   ├── base.py              # LLMProvider protocol (unchanged)
│   ├── groq.py              # NEW: Groq provider implementation
│   ├── fake.py              # Test provider (unchanged)
│   └── grok.py              # KEEP for reference/deprecation
├── config.py                # ProviderConfig validation update
└── _paths.py                # Path utilities (unchanged)

config/vibes/
└── saas.yaml                # Provider config update

tests/
├── unit/llm/
│   ├── test_groq_provider.py     # NEW: Groq provider tests
│   └── test_provider_config.py   # Update: validate "groq" provider
├── test_llm_provider.py          # Update: replace Ollama with Groq tests
└── test_config_vibe.py           # Update: provider config tests
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `groq.py` provider in existing `llm/` package follows existing pattern (`grok.py`, `fake.py`).

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| None | N/A | All gates pass |

---

## Phase 0: Research

### Research Tasks

1. **Groq API Compatibility**: Verify Groq API is fully OpenAI-compatible for chat completions endpoint
2. **Model Availability**: Confirm gpt-oss-120b is available on Groq
3. **Authentication Pattern**: Verify Bearer token authentication with GROQ_API_KEY
4. **Rate Limits**: Understand Groq rate limits and retry-after headers
5. **Error Response Format**: Map Groq error codes to existing LLMProviderError hierarchy

### Research Findings (to be consolidated in research.md)

*This section will be filled after research agents complete their tasks.*

---

## Phase 1: Design & Contracts

### Data Model (data-model.md)

**Entities**:

1. **ProviderConfig** (existing, extended)
   - name: Literal["groq", "fake"] — provider identifier
   - model: str — model name (e.g., "gpt-oss-120b")
   - base_url: str — API base URL (default: "https://api.groq.com/openai/v1")
   - timeout_seconds: float — per-request timeout (default: 30.0)
   - api_key_env: str — environment variable name (default: "GROQ_API_KEY")

2. **GroqProvider** (new implementation)
   - Implements LLMProvider protocol
   - Fields: _base_url, _model, _timeout_seconds, _api_key
   - Methods: generate(), provider_name, model_name, base_url properties

3. **LLMResponse** (existing, reused)
   - text: str — generated text
   - provider: str — provider identity ("groq")
   - model: str — model name
   - duration_seconds: float — client-side latency
   - metadata: dict — full API response for debugging

### Contracts

**Internal Interface**: LLMProvider protocol (unchanged)
- `generate(prompt, system_prompt=None, temperature=None, timeout_seconds=None) -> LLMResponse`
- `provider_name` property
- `model_name` property
- `base_url` property

**Configuration Contract**: saas.yaml provider section
```yaml
provider:
  name: "groq"
  model: "gpt-oss-120b"
  base_url: "https://api.groq.com/openai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROQ_API_KEY"
```

### Quickstart Guide (quickstart.md)

**Prerequisites**:
- Groq API key from https://console.groq.com
- .env file with GROQ_API_KEY=your-key

**Validation Steps**:
1. Update saas.yaml with Groq provider config
2. Set GROQ_API_KEY in .env
3. Run classification page: `streamlit run src/productsignal/app/Home.py`
4. Navigate to AI Classification page
5. Click "Start Classification" on unclassified feedback
6. Verify classifications are created with all required fields

**Expected Outcomes**:
- Feedback records receive structured classifications
- All required fields populated: category, sentiment, severity, intent, summary, confidence, evidence quotes
- No errors in console related to provider initialization

---

## Phase 2: Task Breakdown (for /speckit.tasks)

*This section will be generated by the `/speckit.tasks` command based on this plan.*

### Implementation Tasks (preview):
1. Create `src/productsignal/llm/groq.py` - Groq provider implementation
2. Update `config/vibes/saas.yaml` - Groq provider configuration
3. Update `src/productsignal/config.py` - ProviderConfig validation for "groq"
4. Update `src/productsignal/llm/__init__.py` - Factory function for "groq"
5. Create `tests/unit/llm/test_groq_provider.py` - Unit tests for Groq provider
6. Update `tests/test_llm_provider.py` - Replace Ollama tests with Groq tests
7. Update `tests/unit/llm/test_provider_config.py` - Validate "groq" provider
8. Update `tests/test_config_vibe.py` - Provider config tests
9. Run full test suite to verify 476+ tests pass
10. Test manually with valid Groq API key