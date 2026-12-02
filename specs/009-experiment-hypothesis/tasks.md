---

description: "Task list template for feature implementation"
---

# Tasks: Experiment Hypothesis Generator

**Input**: Design documents from `/specs/009-experiment-hypothesis/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: The examples below include test tasks. Tests are OPTIONAL - only include them if explicitly requested in the feature specification.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/` at repository root
- **Web app**: `backend/src/`, `frontend/src/`
- **Mobile**: `api/src/`, `ios/src/` or `android/src/`
- Paths shown below assume single project - adjust based on plan.md structure

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create `src/productsignal/experiments/` package directory structure with `__init__.py`
- [X] T002 Add `experiments` package exports in `src/productsignal/experiments/__init__.py` (engine, repository, service, validation, prompting, export)
- [X] T003 [P] Create `tests/unit/experiments/` directory with `__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Database Migration
- [X] T004 Add `version_history` column to `experiments` table in `src/productsignal/db/connection.py` migration logic (data-model.md Entity: Experiment.version_history)
- [X] T005 Add `opportunity_brief_id` column to `experiments` table in `src/productsignal/db/connection.py` migration logic with FK to `opportunity_briefs.brief_id` (data-model.md Entity: Experiment.opportunity_brief_id)
- [X] T006 [P] Verify `experiments` table exists with all required columns and foreign keys in `src/productsignal/db/schema.sql`

### Configuration
- [X] T007 Verify `experiment_hypothesis_template` and `evidence_guardrails` exist in `config/vibes/saas.yaml` (contracts/ Configuration Contract)
- [X] T008 [P] Verify `ProviderConfig` supports all experiment-related fields (rpm, rpd, tpm, max_batch_size, parallel_workers) in `src/productsignal/config.py`

### Error Types
- [X] T009 Create error types in `src/productsignal/experiments/models.py`: `ExperimentError`, `OpportunityNotFoundError`, `OpportunityBriefNotFoundError`, `NoClassifiedFeedbackError`, `ValidationError`, `LLMProviderError`, `DatabaseError`, `ExportError` (contracts/ Error Types)

### LLM Provider Integration
- [X] T010 Verify existing `create_provider()` factory supports all required providers (Gemini, Anthropic, OpenAI) in `src/productsignal/llm/__init__.py` (contracts/ LLM Provider Contract)
- [X] T011 [P] Verify `LLMProvider` protocol supports structured output generation in `src/productsignal/llm/base.py`

---

## Phase 3: User Story 1 - Generate Experiment Hypothesis from Approved Opportunity (Priority: P1) 🎯 MVP

**Goal**: Generate structured experiment hypotheses from scored opportunities with all 7 required components, evidence references, and validation

**Independent Test**: Can be fully tested by providing a scored opportunity with evidence and verifying the generated hypothesis contains all 7 required components with proper evidence references.

### Tests for User Story 1 (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T012 [P] [US1] Contract test for `ExperimentEngine.generate()` in `tests/unit/experiments/test_engine.py`
- [ ] T013 [P] [US1] Integration test for hypothesis generation flow in `tests/integration/test_hypothesis_generation.py`
- [ ] T014 [P] [US1] Unit test for citation extraction regex in `tests/unit/experiments/test_validation.py`

### Implementation for User Story 1

#### Data Models
- [X] T015 [P] [US1] Create `ExperimentComponent` model in `src/productsignal/experiments/models.py` (data-model.md Entity: ExperimentComponent - fields: component_type, content, evidence_refs, is_fact, assumptions, is_suggested, actual_value; validation: is_fact=true requires evidence_refs, citations format)
- [X] T016 [P] [US1] Create `EvidenceReference` model in `src/productsignal/experiments/models.py` (data-model.md Entity: EvidenceReference - fields: feedback_id, quote, supports enum, relevance_score; validation: quote verbatim, supports enum)
- [X] T016 [P] [US1] Create `Experiment` model in `src/productsignal/experiments/models.py` (data-model.md Entity: Experiment - fields: experiment_id, opportunity_id, opportunity_brief_id, product_id, status enum, components dict, evidence_references list, version_history list, generated_at, updated_at; validation: status enum, 7 components required)
- [X] T017 [P] [US1] Create `ExperimentGenerationRequest` model in `src/productsignal/experiments/models.py` (data-model.md Entity: ExperimentGenerationRequest - fields: opportunity_id, opportunity_brief_id, temperature default 0.1, max_tokens default 8192, include_evidence default true)
- [X] T018 [P] [US1] Create `ValidationResult` model in `src/productsignal/experiments/models.py` (data-model.md Entity: ValidationResult - fields: is_valid, unsupported_claims, missing_components, evidence_coverage, fact_assumption_ratio; validation: is_valid=true only if unsupported_claims empty, missing_components empty, evidence_coverage=1.0)
- [X] T019 [P] [US1] Create error types in `src/productsignal/experiments/models.py`: `OpportunityNotFoundError`, `OpportunityBriefNotFoundError`, `NoClassifiedFeedbackError`, `ValidationError`, `LLMProviderError`, `DatabaseError`, `ExportError` (contracts/ Error Types)
- [X] T020 [P] [US1] Create `VersionSnapshot` model in `src/productsignal/experiments/models.py` (data-model.md Entity: VersionSnapshot - fields: timestamp, user, changes object, status_snapshot)

#### Prompting
- [X] T021 [US1] Create `build_experiment_prompt()` in `src/productsignal/experiments/prompting.py` - constructs prompt with 7 component definitions from saas.yaml, cluster evidence (feedback texts, categories, sentiments, segments, dates), opportunity scores, citation format instructions (research.md: structured prompt with inline citations, fact/assumption labeling)
- [X] T022 [US1] Create citation formatting function in `src/productsignal/experiments/prompting.py` - formats inline citations as `[FEEDBACK_ID: "verbatim quote"]` (research.md: inline citation format)
- [X] T023 [US1] Create few-shot examples in `src/productsignal/experiments/prompting.py` for consistent formatting (research.md: few-shot examples for format consistency)

#### Generation Engine
- [X] T024 [US1] Create `ExperimentEngine` class in `src/productsignal/experiments/engine.py` with `generate(request)` method (contracts/ ExperimentEngine.generate)
- [X] T025 [US1] Implement opportunity/brief/cluster/feedback loading in `ExperimentEngine.generate()` (contracts/ ExperimentEngine Behavior steps 1-2)
- [X] T026 [US1] Implement provider-specific structured output in `ExperimentEngine.generate()` - OpenAI JSON schema, Anthropic tool use, Gemini response_mime_type (research.md: provider-specific structured output, contracts/ LLM Provider Contract)
- [X] T027 [US1] Implement JSON response parsing into `Experiment` model in `ExperimentEngine.generate()` (contracts/ ExperimentEngine Behavior steps 4-5)
- [X] T028 [US1] Implement retry logic (3 retries, exponential backoff for 429, immediate failure for 5xx) in `ExperimentEngine.generate()` (research.md: retry logic, contracts/ ExperimentEngine Errors)

#### Validation Pipeline
- [X] T029 [US1] Create `ValidationPipeline` class in `src/productsignal/experiments/validation.py` with `validate(experiment)` method (contracts/ ValidationPipeline.validate)
- [X] T030 [US1] Implement completeness check (all 7 required components present) in `ValidationPipeline.validate()` (contracts/ ValidationPipeline Checks #1, data-model.md ExperimentComponent validation)
- [X] T031 [US1] Implement evidence coverage check (100% factual claims have ≥1 evidence ref) in `ValidationPipeline.validate()` (contracts/ ValidationPipeline Checks #2, data-model.md ValidationResult evidence_coverage=1.0)
- [X] T032 [US1] Implement evidence validity check (feedback_ids exist in cluster, quotes match verbatim) in `ValidationPipeline.validate()` (contracts/ ValidationPipeline Checks #3, data-model.md EvidenceReference validation: quote verbatim)
- [X] T033 [US1] Implement fact/assumption check (facts have evidence, assumptions labeled) in `ValidationPipeline.validate()` (contracts/ ValidationPipeline Checks #4, data-model.md ExperimentComponent is_fact validation)
- [X] T034 [US1] Implement guardrails enforcement (require_evidence_references=true, max_claims_without_evidence=0, distinguish_facts_from_assumptions=true) in `ValidationPipeline.validate()` (contracts/ ValidationPipeline Checks #5, FR-018, FR-019, FR-004)
- [X] T035 [US1] Implement citation extraction regex in `src/productsignal/experiments/validation.py` - extracts `[FEEDBACK_ID: "verbatim quote"]` (research.md: inline citation format, contracts/ ValidationPipeline)

#### Repository
- [X] T036 [US1] Create `ExperimentRepository` class in `src/productsignal/experiments/repository.py` with `create()`, `get()`, `get_by_opportunity()`, `get_by_brief()`, `update()`, `update_status()`, `append_version()`, `list_by_product()`, `get_evidence_for_experiment()`, `get_feedback_by_id()` methods (contracts/ ExperimentRepository)

#### Service Layer
- [X] T037 [US1] Create `ExperimentService` class in `src/productsignal/experiments/service.py` with `generate_and_store()`, `get_experiment()`, `update_section()`, `approve_experiment()`, `archive_experiment()`, `list_experiments()`, `record_actual_results()` methods (contracts/ ExperimentService)

#### Package Export
- [X] T038 [P] [US1] Export all public classes in `src/productsignal/experiments/__init__.py`: models, engine, repository, service, validation, prompting, export

---

## Phase 4: User Story 2 - Review and Refine Hypothesis (Priority: P2)

**Goal**: Enable human review, editing, and approval workflow with status transitions and version history

**Independent Test**: Can be fully tested by generating a hypothesis, editing sections, changing status through workflow (draft → reviewed → approved → archived), and verifying audit trail.

### Tests for User Story 2 (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T040 [P] [US2] Unit test for status transition logic in `tests/unit/experiments/test_service.py`
- [ ] T041 [P] [US2] Unit test for version history recording in `tests/unit/experiments/test_repository.py`

### Implementation for User Story 2

#### Service Layer Extensions
- [ ] T042 [US2] Implement `update_section(brief_id, section_name, new_content, user)` in `ExperimentService` - updates section, appends to version history (contracts/ ExperimentService.update_section, data-model.md VersionSnapshot)
- [ ] T043 [US2] Implement `approve_experiment(experiment_id, user)` in `ExperimentService` - validates guardrails, snapshots version, updates status (contracts/ ExperimentService.approve_experiment, data-model.md State Transitions)
- [ ] T044 [US2] Implement `archive_experiment(experiment_id, user)` in `ExperimentService` - updates status to archived (contracts/ ExperimentService.archive_experiment)
- [ ] T044 [US2] Implement `update_section()` in `ExperimentRepository` - updates section content, appends version snapshot (contracts/ ExperimentRepository.append_version, data-model.md VersionSnapshot)
- [ ] T045 [US2] Implement `update_status()` in `ExperimentRepository` - updates status, appends version snapshot with rationale (contracts/ ExperimentRepository.update_status)
- [ ] T045 [US2] Implement `append_version()` in `ExperimentRepository` - appends VersionSnapshot to version_history JSON (contracts/ ExperimentRepository.append_version, data-model.md VersionSnapshot format)

---

## Phase 5: User Story 3 - Evidence Traceability in Hypotheses (Priority: P1)

**Goal**: Enable stakeholders to verify every claim in the hypothesis is backed by actual customer feedback with clickable evidence references

**Independent Test**: Can be fully tested by generating a hypothesis and verifying every evidence reference links to valid feedback records with verbatim quotes.

### Tests for User Story 3 (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T046 [P] [US3] Unit test for citation extraction and verification in `tests/unit/experiments/test_validation.py`
- [ ] T047 [P] [US3] Integration test for evidence panel display in `tests/integration/test_evidence_traceability.py`

### Implementation for User Story 3

#### Evidence Traceability (Backend)
- [ ] T048 [US3] Implement citation extraction in `ValidationPipeline.validate()` - regex for `[FEEDBACK_ID: "verbatim quote"]` format (research.md: inline citation format, contracts/ ValidationPipeline Checks #3)
- [ ] T049 [US3] Implement quote verbatim verification against source feedback text in `ValidationPipeline.validate()` (data-model.md EvidenceReference validation: quote must be exact verbatim substring)
- [ ] T050 [US3] Implement supports field validation (enum: problem_statement, hypothesis_statement, target_segment, primary_metric, secondary_metrics, test_approach, guardrails) in `ValidationPipeline.validate()` (data-model.md EvidenceReference.supports enum)
- [ ] T051 [US3] Implement relevance_score calculation in `ValidationPipeline.validate()` (data-model.md EvidenceReference.relevance_score 0.0-1.0)

#### Evidence Panel Data (Backend)
- [ ] T052 [US3] Add `get_evidence_for_experiment(experiment_id)` in `ExperimentRepository` - returns evidence references with feedback text, source, date, segment, similarity (contracts/ Streamlit Page Contract evidence panel)
- [ ] T053 [US3] Add `get_feedback_by_id(feedback_id)` in `ExperimentRepository` - returns full feedback with metadata (contracts/ Streamlit Page Contract evidence panel)

---

## Phase 6: Streamlit UI Page (User Stories 1, 2, 3)

**Goal**: Build the Streamlit page for hypothesis generation, review, evidence traceability, and workflow

### Tests for UI (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T054 [P] [US1] UI integration test for hypothesis generation flow in `tests/test_experiments_page.py`
- [ ] T055 [P] [US2] UI integration test for status workflow in `tests/test_experiments_page.py`
- [ ] T056 [P] [US3] UI integration test for evidence panel in `tests/test_experiments_page.py`

### Implementation for UI

#### Page Structure
- [ ] T057 [US1] Create `src/productsignal/app/pages/5_Experiment_Hypothesis.py` - main page entry point (plan.md Project Structure)
- [ ] T058 [US1] Implement page header, sidebar integration, active product check (plan.md Project Structure)
- [ ] T059 [US1] Implement opportunity brief selection dropdown with approved briefs (contracts/ Streamlit Page Contract)

#### Generation UI
- [ ] T060 [US1] Implement generation progress bar with status updates (contracts/ Streamlit Page Contract Session State: generating, generation_progress, generation_status)
- [ ] T061 [US1] Implement generated hypothesis display with all 7 components (contracts/ Streamlit Page Contract Session State: generated_experiment)
- [ ] T062 [US1] Implement clickable citations in section text (contracts/ Streamlit Page Contract: evidence panel)
- [ ] T063 [US3] Implement evidence panel - clickable citation opens panel with original feedback text, source, date, segment, similarity (contracts/ Streamlit Page Contract evidence panel, quickstart.md Scenario 3)

#### Review/Edit UI
- [ ] T064 [US2] Implement section editing - click pencil icon to edit section content (contracts/ Streamlit Page Contract Callbacks: on_section_edit, on_save_edit)
- [ ] T065 [US2] Implement auto-save on edit with version history recording (contracts/ Streamlit Page Contract Callbacks: on_save_edit)
- [ ] T066 [US2] Implement status workflow buttons: Review, Approve, Archive (contracts/ Streamlit Page Contract Callbacks: on_review_click, on_approve_click, on_archive_click)
- [ ] T067 [US2] Implement status badge display (Draft/Reviewed/Approved/Archived) with colors
- [ ] T068 [US2] Implement version history panel with timestamps, user, changes diff (contracts/ Streamlit Page Contract Session State: show_history)

#### Validation & Error UI
- [ ] T069 [US1] Display validation results - green checkmark for pass, red warnings for unsupported claims (contracts/ Streamlit Page Contract Session State: validation_result)
- [ ] T069 [US1] Display error messages for generation failures (contracts/ Streamlit Page Contract Session State: error_message)
- [ ] T070 [US1] Implement retry button for failed generations (quickstart.md Scenario 6)

#### Export UI (P1)
- [ ] T071 [US1] Implement export buttons for Markdown, PDF, HTML (FR-021, contracts/ ExperimentExporter)
- [ ] T072 [US1] Implement export download with proper filename (contracts/ ExperimentExporter.export)

---

## Phase 7: Export Module (P1)

**Goal**: Export hypotheses as Markdown, PDF, and HTML

### Tests for Export (OPTIONAL - only if tests requested) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T073 [P] [US1] Unit test for Markdown export in `tests/unit/experiments/test_export.py`
- [ ] T074 [P] [US1] Unit test for PDF export in `tests/unit/experiments/test_export.py`
- [ ] T075 [P] [US1] Unit test for HTML export in `tests/unit/experiments/test_export.py`

### Implementation for Export

- [ ] T076 [US1] Create `ExperimentExporter` class in `src/productsignal/experiments/export.py` with `export(experiment, format, include_evidence, include_history)` method (contracts/ ExperimentExporter)
- [ ] T077 [US1] Implement Markdown export in `ExperimentExporter.export()` - formats sections, evidence refs, version history (contracts/ ExperimentExporter, FR-021)
- [ ] T078 [US1] Implement PDF export in `ExperimentExporter.export()` using `reportlab` or `weasyprint` (contracts/ ExperimentExporter, FR-021)
- [ ] T079 [US1] Implement HTML export in `ExperimentExporter.export()` - styled HTML with evidence panel (contracts/ ExperimentExporter, FR-021)

---

## Phase 8: Edge Case Handling & Error Recovery

**Goal**: Handle edge cases gracefully with clear user feedback

- [ ] T080 [US1] Implement error handling for missing cluster evidence - clear error message (quickstart.md Scenario 4, FR-016)
- [ ] T081 [US1] Implement error handling for LLM unavailable - clear error, retry option, preserve draft (quickstart.md Scenario 6, FR-013)
- [ ] T082 [US1] Implement handling for conflicting feedback - mixed sentiment reflection (quickstart.md Scenario 5)
- [ ] T083 [US1] Implement handling for very long feedback texts - truncate with ellipsis, link to full (Edge Cases #4)
- [ ] T084 [US1] Implement retry logic with exponential backoff in `ExperimentEngine.generate()` (research.md: retry logic, contracts/ ExperimentEngine Behavior)

---

## Phase 8: Unit Tests

**Goal**: Comprehensive unit test coverage for all experiments package modules

- [ ] T085 [P] Create `tests/unit/experiments/test_models.py` - tests for all Pydantic models (SectionContent, EvidenceReference, Experiment, ValidationResult, etc.)
- [ ] T086 [P] Create `tests/unit/experiments/test_prompting.py` - tests for prompt construction, citation formatting, few-shot examples
- [ ] T087 [P] Create `tests/unit/experiments/test_engine.py` - tests for generation engine, structured output parsing, retry logic
- [ ] T088 [P] Create `tests/unit/experiments/test_validation.py` - tests for validation pipeline, citation extraction, guardrails
- [ ] T089 [P] Create `tests/unit/experiments/test_repository.py` - tests for CRUD, status transitions, version history
- [ ] T090 [P] Create `tests/unit/experiments/test_service.py` - tests for service layer orchestration
- [ ] T091 [P] Create `tests/unit/experiments/test_validation.py` - tests for validation pipeline, citation extraction, guardrails
- [ ] T092 [P] Create `tests/unit/experiments/test_export.py` - tests for Markdown, PDF, HTML export
- [ ] T093 [P] Create `tests/unit/experiments/test_prompting.py` - tests for prompt construction, citation formatting

---

## Phase 9: Integration Tests

**Goal**: End-to-end integration tests for the full hypothesis generation workflow

- [ ] T094 [P] Create `tests/integration/test_hypothesis_generation.py` - integration test for full generation flow
- [ ] T095 [P] Create `tests/integration/test_evidence_traceability.py` - integration test for evidence traceability
- [ ] T096 [P] Create `tests/test_experiments_page.py` - Streamlit page integration tests (UI flow, status transitions, evidence panel)

---

## Phase 9: Polish & Cross-Cutting Concerns

- [ ] T097 [P] Documentation updates in `docs/` (if docs exist)
- [ ] T098 [P] Run quickstart.md validation scenarios (quickstart.md Scenarios 1-6)
- [ ] T099 Code cleanup and refactoring
- [ ] T100 [P] Performance optimization - ensure generation < 30s for 50 items (SC-001)
- [ ] T101 [P] Security hardening - sanitize LLM inputs, validate outputs
- [ ] T102 [P] Run full test suite: `python -m pytest tests/ -x -q` (target: 516+ tests passing)
- [ ] T103 Update STATUS.md with experiment hypothesis completion

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - **BLOCKS all user stories**
- **User Stories (Phase 3-5)**: All depend on Foundational phase completion
  - US1 (P1) and US3 (P1) can proceed in parallel after Foundational
  - US2 (P2) can proceed after Foundational, integrates with US1
  - UI (Phase 6) depends on US1, US2, US3 backend completion
  - Export (Phase 7) depends on US1, US2 backend completion
- **Polish (Phase 9)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 3 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P2)**: Can start after Foundational (Phase 2) - Integrates with US1 but should be independently testable
- **UI (Phase 6)**: Depends on US1, US2, US3 backend completion
- **Export (Phase 7)**: Depends on US1, US2 backend completion

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Models before services
- Services before UI
- Core implementation before integration
- Story complete before moving to next priority

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel
- All Foundational tasks marked [P] can run in parallel (within Phase 2)
- Once Foundational phase completes, US1 and US3 can start in parallel
- All tests for a user story marked [P] can run in parallel
- Models within a story marked [P] can run in parallel
- Different user stories can be worked on in parallel by different team members

---

## Parallel Example: User Story 1 & 3 (both P1)

```bash
# Launch all models for US1 together:
Task: "T015 [P] [US1] Create ExperimentComponent model in src/productsignal/experiments/models.py"
Task: "T016 [P] [US1] Create EvidenceReference model in src/productsignal/experiments/models.py"
Task: "T016 [P] [US1] Create Experiment model in src/productsignal/experiments/models.py"
Task: "T017 [P] [US1] Create ExperimentGenerationRequest model in src/productsignal/experiments/models.py"
Task: "T018 [P] [US1] Create ValidationResult model in src/productsignal/experiments/models.py"
Task: "T019 [P] [US1] Create error types in src/productsignal/experiments/models.py"
Task: "T020 [P] [US1] Create VersionSnapshot model in src/productsignal/experiments/models.py"

# Launch all validation tasks together:
Task: "T029 [US1] Create ValidationPipeline class in src/productsignal/experiments/validation.py"
Task: "T030 [US1] Implement completeness check in ValidationPipeline.validate()"
Task: "T031 [US1] Implement evidence coverage check in ValidationPipeline.validate()"
Task: "T032 [US1] Implement evidence validity check in ValidationPipeline.validate()"
Task: "T033 [US1] Implement fact/assumption check in ValidationPipeline.validate()"
Task: "T034 [US1] Implement guardrails enforcement in ValidationPipeline.validate()"
Task: "T035 [US1] Implement citation extraction regex in validation.py"

# Launch US3 evidence traceability tasks in parallel with US1:
Task: "T048 [US3] Implement citation extraction in ValidationPipeline.validate()"
Task: "T049 [US3] Implement quote verbatim verification in ValidationPipeline.validate()"
Task: "T050 [US3] Implement supports field validation in ValidationPipeline.validate()"
Task: "T051 [US3] Implement relevance_score calculation in ValidationPipeline.validate()"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL - blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Test User Story 1 independently (quickstart.md Scenario 1)
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → Deploy/Demo (MVP!)
3. Add User Story 3 → Test independently → Deploy/Demo
4. Add User Story 2 → Test independently → Deploy/Demo
4. Add UI → Test independently → Deploy/Demo
5. Add Export (P1) → Test independently → Deploy/Demo
5. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together
2. Once Foundational is done:
   - Developer A: User Story 1 (Engine, Validation, Repository, Service)
   - Developer B: User Story 3 (Evidence Traceability, Evidence Panel Data)
   - Developer C: User Story 2 (Workflow, Version History)
3. Stories complete and integrate independently
4. Developer D: UI (Phase 6) after backend stories complete
5. Developer E: Export (Phase 7) after US1/US2 complete

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- Verify tests fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence
- Cite data-model.md Entity.field for each constrained field implementation