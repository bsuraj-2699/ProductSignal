---
description: "Task list for Groq Provider Implementation"
---

# Tasks: Groq Provider Implementation

**Input**: Design documents from `/specs/006-groq-provider/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Tests are REQUIRED per spec (Test-First for New Modules per Constitution). Write tests FIRST, ensure they FAIL before implementation.

**Organization**: Tasks grouped by user story to enable independent implementation and testing.

---

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify existing project structure and dependencies

- [ ] T001 Verify existing project structure: `src/productsignal/llm/`, `config/vibes/`, `tests/unit/llm/` exist
- [ ] T002 Verify dependencies: `requests`, `pydantic`, `python-dotenv`, `pytest` in pyproject.toml
- [ ] T003 [P] Verify existing LLMProvider protocol in `src/productsignal/llm/base.py` is unchanged

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core configuration and validation that MUST be complete before provider implementation

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T004 Update `config/vibes/saas.yaml` provider section to use Groq:
  - name: "groq"
  - model: "gpt-oss-120b"
  - base_url: "https://api.groq.com/openai/v1"
  - timeout_seconds: 30.0
  - api_key_env: "GROQ_API_KEY"
  *(data-model.md: ProviderConfig fields, spec.md FR-007)*

- [ ] T005 Update `src/productsignal/config.py` ProviderConfig validation:
  - Change `name` Literal from `["ollama", "grok", "fake"]` to `["groq", "fake"]`
  - Update default `base_url` to "https://api.groq.com/openai/v1"
  - Update default `api_key_env` to "GROQ_API_KEY"
  - Ensure validation rules per data-model.md: name in ["groq", "fake"], model non-empty, base_url http(s), timeout >0 ≤300, api_key_env non-empty
  *(data-model.md: ProviderConfig validation rules, spec.md FR-008)*

- [ ] T006 [P] Update `src/productsignal/llm/__init__.py` factory function `create_provider()`:
  - Add "groq" case returning `GroqProvider` (to be created in T010)
  - Keep "fake" case for FakeProvider
  - Remove "ollama" case
  - Update error message to list supported providers: 'groq', 'fake'
  *(spec.md FR-001, FR-015)*

---

## Phase 3: User Story 1 - LLM Inference via Groq API (Priority: P1) 🎯 MVP

**Goal**: Implement GroqProvider that conforms to LLMProvider protocol and enables AI classification with gpt-oss-120b

**Independent Test**: Run classification page with valid Groq API key, verify feedback records receive structured classifications with all required fields (category, sentiment, severity, intent, summary, confidence, evidence quotes) — spec.md US1 Independent Test

### Tests for User Story 1 (REQUIRED - Test-First)

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T007 [P] [US1] Create unit test file `tests/unit/llm/test_groq_provider.py` with stub server tests:
  - Test successful generation with Groq API response format
  - Test system_prompt and temperature included in request
  - Test configurable model and base_url
  - Test timeout raises LLMTimeoutError
  - Test per-request timeout override
  - Test connection failure raises LLMConnectionError
  - Test HTTP error status raises LLMResponseError
  - Test malformed JSON raises LLMResponseError
  - Test missing choices array raises LLMResponseError
  - Test missing content field raises LLMResponseError
  - Test error sanitization (no API keys, prompts, response bodies in errors)
  *(spec.md FR-009, FR-010, FR-011, FR-012, FR-013, FR-014; contracts/llm_provider.py GROQ_API_CONTRACT)*

- [ ] T008 [P] [US1] Create integration test in `tests/test_llm_provider.py` for GroqProvider:
  - Test create_provider returns GroqProvider instance from config
  - Test provider_name == "groq", model_name == "gpt-oss-120b"
  - Test generate() returns LLMResponse with text, provider, model, duration, metadata
  *(spec.md FR-001, FR-009)*

### Implementation for User Story 1

- [ ] T009 [P] [US1] Create `src/productsignal/llm/groq.py` - GroqProvider implementation:
  - Class GroqProvider implementing LLMProvider protocol
  - __init__: validate non-empty model, base_url, positive timeout; resolve api_key from GROQ_API_KEY env
  - Properties: provider_name="groq", model_name, base_url
  - generate(): build messages array, POST to {base_url}/chat/completions with Bearer auth, handle responses per data-model.md flow
  - Error handling: LLMConnectionError, LLMTimeoutError, LLMResponseError for all cases
  - Security: never log API keys, prompts, or response bodies in errors
  *(data-model.md: GroqProvider fields/methods, contracts/llm_provider.py LLMProvider protocol, GROQ_API_CONTRACT, spec.md FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014)*

- [ ] T010 [US1] Run unit tests for GroqProvider, fix until all pass:
  - `python -m pytest tests/unit/llm/test_groq_provider.py -v`
  - `python -m pytest tests/test_llm_provider.py -v -k groq`

- [ ] T011 [US1] Verify GroqProvider works with classification pipeline:
  - Run Scenario 1 from quickstart.md (provider initialization)
  - Run Scenario 2 from quickstart.md (simple generation request)
  - Ensure existing fake provider still works

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - Configuration via saas.yaml (Priority: P1)

**Goal**: Ensure Groq provider configuration is fully driven by saas.yaml without code changes

**Independent Test**: Modify saas.yaml to use "groq" provider with gpt-oss-120b and verify system reads and uses this configuration — spec.md US2 Independent Test

### Tests for User Story 2 (REQUIRED)

- [ ] T012 [P] [US2] Add Groq config tests to `tests/unit/llm/test_provider_config.py`:
  - Test valid groq provider config with all fields
  - Test groq provider config with custom model
  - Test groq provider config defaults (base_url, timeout, api_key_env)
  - Test invalid provider name rejected (not "groq" or "fake")
  - Test invalid base_url rejected (not http/https)
  - Test invalid timeout rejected (≤0 or >300)
  - Test empty model rejected
  - Test empty base_url rejected
  - Test empty api_key_env rejected
  - Test extra fields rejected (extra="forbid")
  *(data-model.md: ProviderConfig validation rules, contracts/llm_provider.py PROVIDER_CONFIG_CONTRACT, spec.md FR-007, FR-008)*

- [ ] T013 [P] [US2] Add Groq vibe config tests to `tests/test_config_vibe.py`:
  - Test saas_vibe_has_provider_config with name="groq", model="gpt-oss-120b"
  - Test valid_grok_provider_config (renamed from test_valid_grok_provider_config)
  - Test groq_provider_config_defaults
  - Test groq_provider_config_invalid_base_url
  - Test groq_provider_config_invalid_timeout
  - Test groq_provider_config_empty_model
  - Test groq_provider_config_empty_base_url
  - Test groq_provider_config_missing_api_key_env
  - Test provider_config_invalid_name (must be "groq" or "fake")
  - Test fake_provider_still_works
  - Test groq_provider_default_base_url
  - Remove Ollama-related tests
  *(spec.md FR-007, FR-008)*

### Implementation for User Story 2

- [ ] T014 [US2] Run configuration tests, fix until all pass:
  - `python -m pytest tests/unit/llm/test_provider_config.py -v -k groq`
  - `python -m pytest tests/test_config_vibe.py -v -k groq`

- [ ] T015 [US2] Verify Scenario 1 from quickstart.md works:
  - ProviderConfig created from saas.yaml reflects all values correctly
  - create_provider() returns GroqProvider with correct configuration

**Checkpoint**: At this point, User Story 2 should be fully functional and testable independently

---

## Phase 5: User Story 3 - API Key Management via Environment Variable (Priority: P1)

**Goal**: Ensure API key is read from GROQ_API_KEY environment variable with clear error when missing

**Independent Test**: Set GROQ_API_KEY in .env and verify provider reads it correctly; unset and verify clear error — spec.md US3 Independent Test

### Tests for User Story 3 (REQUIRED)

- [ ] T016 [P] [US3] Add API key management tests to `tests/unit/llm/test_groq_provider.py`:
  - Test provider reads GROQ_API_KEY from environment on initialization
  - Test ValueError raised with clear message when GROQ_API_KEY not set
  - Test explicit api_key parameter overrides environment variable
  - Test empty api_key parameter raises ValueError
  *(data-model.md: ProviderConfig api_key property, GroqProvider initialization flow, spec.md FR-004)*

- [ ] T017 [P] [US3] Add error handling tests for missing API key in `tests/test_llm_provider.py`:
  - Test create_provider fails gracefully when GROQ_API_KEY not set
  - Test error message indicates missing environment variable
  *(spec.md FR-004, FR-015)*

### Implementation for User Story 3

- [ ] T018 [US3] Verify API key handling in GroqProvider.__init__:
  - Reads from os.environ.get(api_key_env) 
  - Raises ValueError if not set with clear message
  - No default fallback
  *(data-model.md: ProviderConfig api_key property, GroqProvider initialization flow)*

- [ ] T019 [US3] Run API key management tests:
  - `python -m pytest tests/unit/llm/test_groq_provider.py -v -k api_key`
  - `python -m pytest tests/test_llm_provider.py -v -k groq`
  - Run Scenario 4a from quickstart.md (missing API key)

**Checkpoint**: At this point, User Story 3 should be fully functional and testable independently

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end validation, full test suite, documentation

- [ ] T020 Run full test suite to verify 476+ tests pass:
  - `python -m pytest tests/ -x`
  - All existing tests must pass (no regressions)
  - All new Groq tests must pass

- [ ] T021 [P] Run Scenario 3 from quickstart.md - Full classification pipeline end-to-end:
  - Start Streamlit app
  - Create/select product project
  - Import feedback via Feedback Ingestion
  - Run AI Classification with Groq provider
  - Verify all required fields populated in classifications

- [ ] T022 [P] Run Scenario 4 from quickstart.md - Error handling validation:
  - Test 4b: Invalid model handling
  - Test 4c: Timeout handling

- [ ] T023 Update any remaining references from "grok"/"ollama" to "groq" in:
  - Comments and docstrings in modified files
  - STATUS.md if it references old provider
  - Any example configs or documentation

- [ ] T024 Verify Constitution v3.0.0 compliance:
  - Principle I: Fixed Technology Stack uses Groq with gpt-oss-120b ✓
  - Principle III: Extend, Don't Rewrite - new module, config-driven ✓
  - Principle IV: PRD as Source of Truth - saas.yaml drives config ✓
  - Principle V: P0-First - enables AI Classification (P0 Feature 5) ✓

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup - BLOCKS all user stories
- **User Stories (Phase 3-5)**: All depend on Foundational (Phase 2) completion
  - US1, US2, US3 can proceed in parallel after Phase 2
  - US1 (provider implementation) is the core; US2 (config) and US3 (API key) support it
- **Polish (Phase 6)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Core provider - can start after Phase 2
- **User Story 2 (P1)**: Configuration - can start after Phase 2, needed by US1
- **User Story 3 (P1)**: API key management - can start after Phase 2, needed by US1

### Within Each User Story

- Tests MUST be written and FAIL before implementation
- Models/Entities before Services
- Services before Integration
- Core implementation before validation

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel
- All Foundational tasks marked [P] can run in parallel
- Once Phase 2 completes, all three user stories (US1, US2, US3) can start in parallel
- All tests within a story marked [P] can run in parallel
- Different user stories can be worked on in parallel by different team members

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Create unit test file tests/unit/llm/test_groq_provider.py with stub server tests"
Task: "Create integration test in tests/test_llm_provider.py for GroqProvider"

# Launch implementation tasks:
Task: "Create src/productsignal/llm/groq.py - GroqProvider implementation"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only - Core Provider)

1. Complete Phase 1: Setup (verify existing structure)
2. Complete Phase 2: Foundational (saas.yaml, config.py, factory) - **CRITICAL**
3. Complete Phase 3: User Story 1 (GroqProvider implementation + tests)
4. **STOP and VALIDATE**: Run Scenario 1 & 2 from quickstart.md
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 (Core Provider) → Test independently → **MVP Achieved!**
3. Add User Story 2 (Configuration) → Test independently → Enhances MVP
4. Add User Story 3 (API Key) → Test independently → Production hardening
5. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:
1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: User Story 1 (Core Provider Implementation)
   - Developer B: User Story 2 (Configuration & Validation)
   - Developer C: User Story 3 (API Key Management & Error Handling)
3. Stories complete and integrate independently

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- **Tests MUST fail before implementing** (Test-First per Constitution)
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence