# Implementation Plan: Grok Cloud Provider Configuration

**Branch**: `004-grok-cloud-provider` | **Date**: 2026-11-27 | **Spec**: [specs/004-grok-cloud-provider/spec.md](specs/004-grok-cloud-provider/spec.md)

**Input**: Feature specification from `/specs/004-grok-cloud-provider/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Update the SaaS vibe configuration (saas.yaml) and implement a Grok Cloud (xAI) LLM provider to replace the local Ollama provider for AI classification. The provider will use OpenAI-compatible API format with Grok Cloud (xAI) API at https://api.x.ai/v1, supporting models like "gpt-4o" and "grok-3", with API key sourced from GROK_API_KEY environment variable.

## Technical Context

**Language/Version**: Python 3.12+ (project uses 3.14.7)

**Primary Dependencies**: 
- `openai` (for OpenAI-compatible API client)
- `pydantic==2.14.3` (existing)
- `pydantic-settings==2.16.3` (existing)
- `pytest==9.2.0` (existing)

**Storage**: SQLite (existing, no schema changes needed)

**Testing**: `pytest==9.2.0` (existing); unit tests for provider, integration test for full classification pipeline

**Target Platform**: Local development (macOS/Linux); Streamlit web UI

**Project Type**: Desktop application (Streamlit) with embedded ML pipeline

**Performance Goals**: 
- Classification API call latency < 5s per request
- Support batch processing (batch_size=10 from saas.yaml)
- Retry logic with max_retries=3 (from saas.yaml)

**Constraints**: 
- Constitution Principle I: Fixed Stack - Grok Cloud API (xAI) with GPT models
- Constitution Principle II: Deterministic Scoring - Python computes final score, LLM only classifies
- Constitution Principle III: Extend Don't Rewrite - new provider in `src/productsignal/llm/`
- Constitution Principle IV: PRD Traceability - classification taxonomy unchanged
- Constitution Principle V: P0-First - this enables AI Classification (P0 Feature 5)

**Scale/Scope**: 
- Single provider implementation
- Configuration via saas.yaml + env var
- Single provider class in `src/productsignal/llm/`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|-----------|-------|--------|
| I. Fixed Technology Stack | Uses Grok Cloud API (xAI) with GPT models, local embeddings | ✅ Pass |
| II. Deterministic Scoring | Python computes final score; LLM only classifies | ✅ Pass |
| III. Extend, Don't Rewrite | New provider in `src/productsignal/llm/`; no existing module modified | ✅ Pass |
| IV. PRD as Source of Truth | Classification taxonomy unchanged (12 SaaS categories) | ✅ Pass |
| V. P0-First Development | Enables AI Classification (P0 Feature 5) | ✅ Pass |
| Tech Stack Constraints | Grok Cloud API, local embeddings, SQLite, no auth | ✅ Pass |
| Development Workflow | Spec-driven; config-over-code (saas.yaml); evidence traceability | ✅ Pass |

**No violations. Gate passes.**

## Project Structure

### Documentation (this feature)

```text
specs/004-grok-cloud-provider/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output (internal interfaces)
└── tasks.md             # Phase 2 output (/speckit.tasks command)
```

### Source Code (repository root)

```text
src/productsignal/
├── llm/
│   ├── base.py              # EXISTING - LLMProvider protocol
│   ├── ollama.py            # EXISTING - OllamaProvider (keep for fallback/testing)
│   ├── grok.py              # NEW - GrokCloudProvider (OpenAI-compatible)
│   ├── fake.py              # EXISTING - FakeProvider (testing)
│   └── __init__.py          # EXISTING - exports
├── config.py                # EXISTING - ProviderConfig, load_vibe_config
├── classification/
│   ├── service.py           # EXISTING - classification service (uses LLMProvider)
│   ├── prompting.py         # EXISTING - prompts
│   └── ...
└── config/vibes/
    └── saas.yaml            # EXISTING - update provider section
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `grok.py` provider in existing `llm/` package follows existing pattern (`ollama.py`, `fake.py`).

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| (none) | — | — |

---

## Phase 0: Research

### Unknowns to Resolve

| Unknown | Research Task |
|---------|---------------|
| Grok Cloud API exact model names | Verify available model names (gpt-4o, grok-3, grok-2, etc.) |
| Grok Cloud API authentication format | Confirm Bearer token format and header name |
| Grok Cloud rate limits and quotas | Check rate limits to configure appropriate retry/backoff |
| Grok Cloud API response format | Confirm exact response structure matches OpenAI format |
| Environment variable loading best practice | Confirm pydantic-settings pattern for env var loading |

### Research Output

Will be consolidated in `research.md` with decisions, rationale, and alternatives.

---

## Phase 1: Design & Contracts

### Data Model (`data-model.md`)

**Entities from spec**:
- **ProviderConfig** (extends existing): name="grok", model, base_url="https://api.x.ai/v1", timeout_seconds, api_key_env="GROK_API_KEY"
- **GrokCloudProvider**: Implements LLMProvider protocol

**Configuration (saas.yaml provider section)**:
```yaml
provider:
  name: "grok"
  model: "gpt-4o"  # or "grok-3"
  base_url: "https://api.x.ai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROK_API_KEY"  # references env var
```

### Contracts (`contracts/`)

**Provider Interface** (extends existing `LLMProvider` protocol):
- `provider_name` property → "grok"
- `model_name` property → configurable model
- `generate(prompt, system_prompt, temperature, timeout_seconds)` → `LLMResponse`

**Configuration Model** (`ProviderConfig`):
- `name: Literal["ollama", "grok", "fake"]`
- `model: str`
- `base_url: str` (with validation)
- `timeout_seconds: float`
- `api_key_env: str` (env var name)

### Quickstart (`quickstart.md`)

Validation scenarios:
1. Set `GROK_API_KEY` env var, update saas.yaml provider to grok, run classification → verify API call to https://api.x.ai/v1
2. Missing `GROK_API_KEY` → clear error message
3. Invalid API key → authentication error with clear message
4. Rate limit response → retry logic works (max_retries=3)
5. Classification output format matches existing schema

---

## Phase 2: Implementation Tasks (for `/speckit.tasks`)

Will be generated in Phase 2. Key tasks:
1. Update `config/vibes/saas.yaml` provider section
2. Create `src/productsignal/llm/grok.py` with `GrokCloudProvider`
3. Update `src/productsignal/llm/__init__.py` to export `GrokCloudProvider`
4. Update `src/productsignal/config.py` `ProviderConfig` to support "grok"
5. Update `src/productsignal/llm/base.py` if needed for base_url validation
6. Add unit tests for `GrokCloudProvider` with `FakeProvider` pattern
7. Add integration test for full classification pipeline with Grok Cloud

---

*Plan generated by `/speckit.plan`. Next: Execute Phase 0 research, then Phase 1 design.*