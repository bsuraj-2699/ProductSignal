---
description: "Task list for Grok Cloud Provider Configuration feature implementation"
---

# Tasks: Grok Cloud Provider Configuration

**Input**: Design documents from `/specs/004-grok-cloud-provider/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Test tasks included per user story for independent validation

**Organization**: Tasks grouped by user story to enable independent implementation and testing

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and dependency management

- [ ] T001 Verify `openai` package is in `pyproject.toml` dependencies for OpenAI-compatible API client
- [ ] T002 Create `tests/unit/llm/` directory for unit tests if not exists

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T003 [P] Create `src/productsignal/llm/grok.py` with `GrokCloudProvider` class implementing `LLMProvider` protocol per `contracts/grok_provider.py` (FR-001, FR-002, FR-005, FR-006, FR-007, FR-008)
- [ ] T004 [P] Update `src/productsignal/config.py` `ProviderConfig` to support `"grok"` as a valid provider name per `contracts/provider_config.py` (FR-001, FR-002)
- [ ] T005 [P] Update `src/productsignal/llm/__init__.py` to export `GrokCloudProvider` class
- [ ] T006 [P] Update `config/vibes/saas.yaml` provider section to use Grok Cloud configuration per `contracts/config_update.py` (FR-001, FR-002, FR-003, FR-005, FR-006)
- [ ] T007 [P] Update `src/productsignal/config.py` `load_vibe_config()` to handle `"grok"` provider with `GROK_API_KEY` env var per `contracts/provider_config.py` (FR-003, FR-004)

**Checkpoint**: Foundation ready - Grok Cloud provider implemented, config updated, ready for user stories

---

## Phase 3: User Story 1 - Configure Grok Cloud as LLM Provider (Priority: P1) 🎯 MVP

**Goal**: Configure the SaaS vibe to use Grok Cloud (xAI) as the LLM provider with a GPT model, so that classification uses state-of-the-art models via cloud API.

**Independent Test**: Update saas.yaml, set GROK_API_KEY env var, run classification on sample feedback, verify successful API calls to Grok Cloud with expected structured output.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T008 [P] [US1] Create `tests/unit/llm/test_grok_provider.py` with unit tests for `GrokCloudProvider` initialization and `generate()` method per `contracts/grok_provider.py`
- [ ] T009 [P] [US1] Create `tests/unit/llm/test_provider_config.py` with unit tests for `ProviderConfig` validation (valid/invalid grok config) per `contracts/provider_config.py`
- [ ] T010 [P] [US1] Create `tests/unit/llm/test_grok_integration.py` with integration test for full classification pipeline using Grok Cloud (requires Ollama/Grok Cloud) per `quickstart.md` Scenario 1
- [ ] T011 [US1] Create `tests/integration/test_grok_classification_pipeline.py` with integration test for full classification pipeline with Grok Cloud

### Implementation for User Story 1

- [ ] T012 [US1] Implement `GrokCloudProvider.generate()` in `src/productsignal/llm/grok.py` with OpenAI-compatible chat completions API call to `https://api.x.ai/v1/chat/completions` per `contracts/grok_provider.py` (FR-001, FR-005, FR-006, FR-007, FR-008) - depends on T003
- [ ] T013 [US1] Implement proper error handling in `GrokCloudProvider.generate()` for authentication errors (401), rate limits (429), timeouts, and connection errors per `contracts/grok_provider.py` (FR-001, FR-005) - depends on T012
- [ ] T014 [US1] Implement retry logic with exponential backoff for rate limits (429) and server errors (500+) per `contracts/grok_provider.py` and `research.md` (FR-010) - depends on T012
- [ ] T015 [US1] Ensure `GrokCloudProvider` returns `LLMResponse` with correct format matching existing classification pipeline per `contracts/grok_provider.py` (FR-008, FR-009) - depends on T012

**Checkpoint**: User Story 1 complete - Grok Cloud provider can be used for classification with proper error handling and retries

---

## Phase 4: User Story 2 - Environment Variable Configuration (Priority: P1)

**Goal**: Configure the Grok Cloud API key via environment variable, so that secrets are not stored in configuration files.

**Independent Test**: Set GROK_API_KEY in environment, start application, verify provider reads key from environment and uses it for API authentication.

### Tests for User Story 2

- [ ] T016 [P] [US2] Create `tests/unit/llm/test_env_config.py` with unit tests for environment variable handling (missing key, invalid key, valid key) per `contracts/provider_config.py` and `contracts/grok_provider.py`
- [ ] T012 [US2] Create `tests/unit/llm/test_env_config.py` with tests for `ProviderConfig.api_key` property behavior (reads from env, raises clear error if missing)

### Implementation for User Story 2

- [ ] T013 [US2] Update `src/productsignal/config.py` `ProviderConfig` to include `api_key` property that reads from `os.environ[api_key_env]` and raises clear `ValueError` if not set per `contracts/provider_config.py` (FR-003, FR-004) - depends on T004
- [ ] T014 [US2] Update `src/productsignal/llm/grok.py` `GrokCloudProvider.__init__()` to accept `api_key` parameter and fall back to `GROK_API_KEY` env var with clear error message if missing per `contracts/grok_provider.py` (FR-003, FR-004) - depends on T013
- [ ] T015 [US2] Add validation in `ProviderConfig` to ensure `api_key_env` is set for `"grok"` provider per `contracts/provider_config.py` (FR-003) - depends on T004
- [ ] T016 [US2] Update `src/productsignal/config.py` `load_vibe_config()` to pass `api_key_env` to provider config per `contracts/provider_config.py` (FR-003) - depends on T007

**Checkpoint**: User Story 2 complete - API key securely loaded from environment variable with clear error messages

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Improvements affecting multiple user stories

- [ ] T017 [P] Update `src/productsignal/llm/__init__.py` to export `GrokCloudProvider` class
- [ ] T018 [P] Add docstrings and type hints to all new Grok Cloud modules (`grok.py`, updated `config.py`)
- [ ] T019 [P] Add error handling and user-facing error messages in Streamlit classification page for Grok Cloud (try/except with st.error)
- [ ] T020 [P] Run quickstart.md Scenario 1 (Basic Configuration & Classification) validation
- [ ] T021 [P] Run quickstart.md Scenario 2 (Missing API Key Handling) validation
- [ ] T022 [P] Run quickstart.md Scenario 3 (Invalid API Key Handling) validation
- [ ] T023 [P] Run quickstart.md Scenario 4 (Rate Limit Handling) validation
- [ ] T024 [P] Run quickstart.md Scenario 5 (Model Configuration) validation
- [ ] T025 [P] Run quickstart.md Scenario 6 (Timeout Handling) validation
- [ ] T026 Run all unit tests: `pytest tests/unit/llm/ -v`
- [ ] T027 Run integration test: `pytest tests/integration/test_grok_classification_pipeline.py -v` (requires Ollama/Grok Cloud)
- [ ] T027 Update STATUS.md with Grok Cloud Provider implementation status (Done/Partial)
- [ ] T028 [P] Add Grok Cloud to product workflow diagram in `src/productsignal/app/Home.py`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2) - Core provider implementation
- **User Story 2 (Phase 4)**: Depends on Foundational (Phase 2) - Can start after US1 core implementation
- **Polish (Phase 5)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P1)**: Requires Foundational (Phase 2) - Can start after US1 core implementation works

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Models before services
- Services before endpoints
- Core implementation before integration
- Story complete before moving to next priority

### Parallel Opportunities

- All Foundational tasks marked [P] can run in parallel (T003-T007)
- All US1 test tasks marked [P] can run in parallel (T008-T011)
- US2 tasks can run in parallel with US1 implementation after T003-T007 complete
- All Polish validation tasks marked [P] can run in parallel (T020-T025)

---

## Parallel Example: Foundational Phase (Phase 2)

```bash
# All these can run in parallel - different files, no dependencies:
Task: "Create src/productsignal/llm/grok.py with GrokCloudProvider" (T003)
Task: "Update src/productsignal/config.py ProviderConfig for grok support" (T004)
Task: "Update src/productsignal/llm/__init__.py to export GrokCloudProvider" (T005)
Task: "Update config/vibes/saas.yaml provider section for Grok Cloud" (T006)
Task: "Update src/productsignal/config.py load_vibe_config for grok provider" (T007)
```

---

## Parallel Example: User Story 1 Tests

```bash
# All test files can be created in parallel:
Task: "Create test_grok_provider.py" (T008)
Task: "Create test_provider_config.py" (T009)
Task: "Create test_grok_integration.py" (T010)
Task: "Create test_grok_classification_pipeline.py" (T011)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T002)
2. Complete Phase 2: Foundational (T003-T007) **CRITICAL - blocks all stories**
3. Complete Phase 3: User Story 1 (T008-T015)
4. **STOP and VALIDATE**: Run quickstart.md Scenario 1 - test classification with Grok Cloud
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → **MVP!** (Grok Cloud classification works)
3. Add User Story 2 → Test independently → Secure env var config works
3. Polish & Validate → All scenarios pass

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together (Phase 1-2)
2. Once Foundational is done:
   - Developer A: User Story 1 (core provider implementation + tests)
   - Developer B: User Story 2 (env var config + tests) + Polish
3. Stories integrate independently via shared provider interface

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- Verify tests fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Data model constraints from `data-model.md` cited in implementing tasks:
  - ProviderConfig fields: name="grok", model, base_url, timeout_seconds, api_key_env
  - GrokCloudProvider: model, base_url="https://api.x.ai/v1", timeout_seconds, api_key from env
  - ProviderConfig.api_key property reads from os.environ[api_key_env]
- Constitution Principle I: Fixed Stack - Grok Cloud API (xAI) with GPT models
- Constitution Principle II: Deterministic Scoring - Python computes final score
- Constitution Principle III: Extend Don't Rewrite - new `grok.py` in `llm/` package
- Constitution Principle IV: PRD Traceability - classification taxonomy unchanged
- Constitution Principle V: P0-First - both US1 and US2 are P1