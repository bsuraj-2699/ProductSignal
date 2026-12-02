---
description: "Task list for Opportunity Scoring feature implementation"
---

# Tasks: Opportunity Scoring

**Input**: Design documents from `/specs/003-opportunity-scoring/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Test tasks included per user story for independent validation

**Organization**: Tasks grouped by user story to enable independent implementation and testing

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and dependency management

- [ ] T001 Create `src/productsignal/prioritization/` package directory structure
- [ ] T002 Create `tests/unit/prioritization/` directory for unit tests
- [ ] T003 [P] Create `tests/integration/prioritization/` directory for integration tests

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [ ] T004 [P] Create `src/productsignal/prioritization/models.py` with Pydantic models (ScoringRunRequest, ScoringRunResponse, OpportunityListResponse, OpportunityDetailResponse, OpportunityReviewRequest, EvidenceCreateRequest, DimensionScore, DimensionRecommendation, ScoreAdvisorResult, OpportunityScore, ScoringResult, ScoringRunResult) per `contracts/models.py` and `data-model.md` Entity.Opportunity/OpportunityEvidence fields
- [ ] T005 [P] Create `src/productsignal/prioritization/dimensions.py` implementing all 5 `DimensionCalculator` protocols (FrequencyCalculator, SeverityCalculator, SegmentImpactCalculator, RecencyCalculator, BusinessRelevanceCalculator) per `contracts/dimension_calculator.py` (FR-002, FR-005)
- [ ] T006 [P] Create `src/productsignal/prioritization/advisor.py` implementing `LLMScoreAdvisor` protocol with `LLMScoreAdvisorImpl` class per `contracts/llm_score_advisor.py` (FR-006, FR-011)
- [ ] T007 [P] Create `src/productsignal/prioritization/engine.py` implementing `PrioritizationEngine` protocol with `PrioritizationEngineImpl` class per `contracts/prioritization_engine.py` (orchestrates FR-001 through FR-017)
- [ ] T008 [P] Create `src/productsignal/prioritization/repository.py` implementing `OpportunityRepository` protocol with `SqliteOpportunityRepository` class per `contracts/opportunity_repository.py` (FR-010, FR-012, FR-013)
- [ ] T008 [P] Create `src/productsignal/prioritization/service.py` implementing `PrioritizationService` protocol with `PrioritizationServiceImpl` class per `contracts/prioritization_service.py` (orchestrates FR-001 through FR-017)
- [ ] T009 Create `src/productsignal/prioritization/__init__.py` exporting all public APIs

**Checkpoint**: Foundation ready - all prioritization core components implemented and unit-testable independently

---

## Phase 3: User Story 1 - View Ranked Opportunities (Priority: P1) 🎯 MVP

**Goal**: Execute full scoring pipeline: fetch active clusters → compute 5 dimension scores → apply weights → final score → persist opportunities → display ranked list

**Independent Test**: Create clusters with known metadata, run scoring, verify ranked list with scores matching deterministic formula (Score = (Σ dimension_score × weight) × 20)

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T011 [P] [US1] Create `tests/unit/prioritization/test_dimensions.py` with unit tests for all 5 `DimensionCalculator` implementations and fakes per `contracts/dimension_calculator.py`
- [ ] T012 [P] [US1] Create `tests/unit/prioritization/test_advisor.py` with unit tests for `LLMScoreAdvisorImpl` and `FakeLLMScoreAdvisor` per `contracts/llm_score_advisor.py`
- [ ] T013 [P] [US1] Create `tests/unit/prioritization/test_engine.py` with unit tests for `PrioritizationEngineImpl` and `FakePrioritizationEngine` per `contracts/prioritization_engine.py` (FR-001, FR-004, FR-008)
- [ ] T014 [P] [US1] Create `tests/unit/prioritization/test_repository.py` with unit tests for `SqliteOpportunityRepository` and `FakeOpportunityRepository` per `contracts/opportunity_repository.py`
- [ ] T015 [P] [US1] Create `tests/unit/prioritization/test_service.py` with unit tests for `PrioritizationServiceImpl` and `FakePrioritizationService` per `contracts/prioritization_service.py`
- [ ] T016 [P] [US1] Create `tests/integration/prioritization/test_prioritization_pipeline.py` with integration test for full scoring pipeline (requires Ollama + clusters)

### Implementation for User Story 1

- [ ] T017 [P] [US1] Implement `FrequencyCalculator.calculate()` in `src/productsignal/prioritization/dimensions.py` with count thresholds per `contracts/dimension_calculator.py` and `research.md` (FR-002, FR-005) - depends on T005
- [ ] T018 [P] [US1] Implement `SeverityCalculator.calculate()` in `src/productsignal/prioritization/dimensions.py` with weighted average per `contracts/dimension_calculator.py` and `research.md` (FR-002, FR-005) - depends on T005
- [ ] T019 [P] [US1] Implement `SegmentImpactCalculator.calculate()` in `src/productsignal/prioritization/dimensions.py` with segment concentration per `contracts/dimension_calculator.py` and `research.md` (FR-002, FR-005) - depends on T005
- [ ] T020 [P] [US1] Implement `RecencyCalculator.calculate()` in `src/productsignal/prioritization/dimensions.py` with date decay per `contracts/dimension_calculator.py` and `research.md` (FR-002, FR-005) - depends on T005
- [ ] T021 [P] [US1] Implement `BusinessRelevanceCalculator.calculate()` in `src/productsignal/prioritization/dimensions.py` with multi-factor scoring per `contracts/dimension_calculator.py` and `research.md` (FR-002, FR-005) - depends on T005
- [ ] T022 [US1] Implement `LLMScoreAdvisorImpl.advise()` in `src/productsignal/prioritization/advisor.py` with structured JSON prompt per `contracts/llm_score_advisor.py` (FR-006, FR-011) - depends on T006
- [ ] T023 [US1] Implement `PrioritizationEngineImpl.score_clusters()` in `src/productsignal/prioritization/engine.py` orchestrating 5 calculators + LLM advisor + final score per `contracts/prioritization_engine.py` (FR-001, FR-004, FR-007, FR-008, FR-009, FR-016) - depends on T007, T017-T022
- [ ] T024 [US1] Implement `SqliteOpportunityRepository` all methods in `src/productsignal/prioritization/repository.py` per `contracts/opportunity_repository.py` (FR-010, FR-012, FR-013) - depends on T008
- [ ] T025 [US1] Implement `PrioritizationServiceImpl.run_scoring()` in `src/productsignal/prioritization/service.py` orchestrating clusters → engine → archive → persist per `contracts/prioritization_service.py` (FR-001, FR-010, FR-013, FR-017) - depends on T009, T023, T024
- [ ] T026 [US1] Create `src/productsignal/app/pages/5_Opportunity_Scoring.py` Streamlit page with ranked list view, score breakdown detail, weight config display, and evidence traceability (FR-007, FR-016) - depends on T025
- [ ] T027 [US1] Update `src/productsignal/app/Home.py` to add navigation link to Opportunity Scoring page (page 5) - depends on T026

**Checkpoint**: User Story 1 complete - can run scoring end-to-end and verify ranked opportunities with score breakdowns in UI

---

## Phase 4: User Story 2 - Inspect Score Breakdown (Priority: P1)

**Goal**: Display detailed dimension breakdown for each opportunity with raw inputs, scores, weights, and reasoning

**Independent Test**: Click an opportunity → verify all 5 dimension scores (1-5), weights, weighted contributions, reasoning, and evidence refs are displayed

### Tests for User Story 2

- [ ] T028 [P] [US2] Create `tests/unit/prioritization/test_score_breakdown.py` with tests for score breakdown rendering and evidence traceability

### Implementation for User Story 2

- [ ] T029 [US2] Implement opportunity detail view in `src/productsignal/app/pages/5_Opportunity_Scoring.py` with dimension breakdown table (score, weight, weighted contribution, reasoning, evidence refs) per `contracts/models.py` OpportunityDetailResponse - depends on T026
- [ ] T030 [US2] Implement evidence traceability view showing direct quotes, aggregated statistics, pattern observations with links to source feedback/cluster - depends on T029
- [ ] T031 [US2] Implement missing information flags display for dimensions with missing data per `data-model.md` Opportunity.missing_information - depends on T030

**Checkpoint**: User Story 2 complete - can inspect score breakdown with full transparency

---

## Phase 5: User Story 3 - Configure Scoring Weights (Priority: P2)

**Goal**: Allow users to adjust scoring weights and re-run scoring to see ranking changes

**Independent Test**: Change weights in vibe config, re-run scoring, observe different rankings

### Tests for User Story 3

- [ ] T032 [P] [US3] Create `tests/unit/prioritization/test_config.py` with tests for weight override behavior and validation

### Implementation for User Story 3

- [ ] T033 [US3] Add scoring configuration sidebar/expander in `5_Opportunity_Scoring.py` with weight sliders/inputs for all 5 dimensions (must sum to 1.0) - depends on T026
- [ ] T034 [US3] Wire config overrides to `PrioritizationServiceImpl.run_scoring()` parameters - depends on T025
- [ ] T034 [US3] Add "Re-run with Current Weights" button that triggers scoring with UI-specified weights - depends on T033
- [ ] T035 [US3] Display current active vibe config weights as defaults in UI - depends on T033

**Checkpoint**: User Story 3 complete - can adjust scoring weights and see ranking changes

---

## Phase 6: User Story 4 - Trace Score to Evidence (Priority: P1)

**Goal**: Link each dimension score back to supporting cluster metadata for evidence-based verification

**Independent Test**: View opportunity score breakdown → click dimension → see raw cluster metadata (feedback count, severity distribution, segment distribution, dates) that drove the score

### Tests for User Story 4

- [ ] T036 [P] [US4] Create `tests/unit/prioritization/test_evidence_traceability.py` with tests for evidence linking and metadata drill-down

### Implementation for User Story 4

- [ ] T037 [US4] Implement evidence drill-down in `5_Opportunity_Scoring.py`: click dimension → show raw cluster metadata (feedback_count, severity_distribution, segment_distribution, first/last observed dates, related_product_areas) that drove the score - depends on T029
- [ ] T038 [US4] Implement "View Cluster" link from opportunity to Problem Clustering page (page 4) for full cluster evidence - depends on T037
- [ ] T039 [US4] Implement opportunity_evidence population during scoring: create direct_quote, aggregated_statistic, pattern_observation records linking opportunity to source feedback/cluster metadata per `data-model.md` OpportunityEvidence - depends on T024

**Checkpoint**: User Story 4 complete - can trace every score to source evidence

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements affecting multiple user stories

- [ ] T040 [P] Add docstrings and type hints to all new prioritization modules
- [ ] T041 [P] Add error handling and user-facing error messages in Streamlit page (try/except with st.error)
- [ ] T042 [P] Run quickstart.md Scenario 1 (Full Pipeline) validation
- [ ] T043 [P] Run quickstart.md Scenario 2 (Weight Configuration) validation
- [ ] T044 [P] Run quickstart.md Scenario 3 (Missing Data) validation
- [ ] T045 [P] Run quickstart.md Scenario 4 (Re-run Idempotency) validation
- [ ] T046 [P] Run quickstart.md Scenario 5 (Review Workflow) validation
- [ ] T047 [P] Run quickstart.md Scenario 6 (LLM Rationale) validation
- [ ] T048 [P] Run quickstart.md Scenario 7 (Performance) validation - target <5s for 50 clusters
- [ ] T049 Run all unit tests: `pytest tests/unit/prioritization/ -v`
- [ ] T050 Run integration test: `pytest tests/integration/prioritization/ -v` (requires Ollama)
- [ ] T051 Update STATUS.md with Opportunity Scoring implementation status (Done/Partial)
- [ ] T052 [P] Add opportunity scoring to product workflow diagram in `src/productsignal/app/Home.py`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2) - core scoring pipeline
- **User Story 2 (Phase 4)**: Depends on User Story 1 (needs scored opportunities to display) + Foundational
- **User Story 3 (Phase 5)**: Depends on User Story 1 (needs scoring pipeline) + Foundational
- **User Story 4 (Phase 6)**: Depends on User Story 2 (needs detail view) + Foundational
- **Polish (Phase 7)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P1)**: Requires User Story 1 scored opportunities to display - Can start after US1 core pipeline works
- **User Story 3 (P2)**: Requires User Story 1 scoring pipeline - Can start after US1 core pipeline works
- **User Story 4 (P1)**: Requires User Story 2 detail view + evidence - Can start after US2 detail view works

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Models before services
- Services before endpoints
- Core implementation before integration
- Story complete before moving to next priority

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel (T001-T003)
- All Foundational tasks marked [P] can run in parallel (T004-T008)
- All US1 test tasks marked [P] can run in parallel (T011-T016)
- All US1 calculator implementations marked [P] can run in parallel (T017-T021)
- US2, US3, US4 can be worked on in parallel after US1 core pipeline works
- All Polish validation tasks marked [P] can run in parallel (T042-T048)

---

## Parallel Example: Foundational Phase (Phase 2)

```bash
# All these can run in parallel - different files, no dependencies:
Task: "Create prioritization/models.py with Pydantic models" (T004)
Task: "Create prioritization/dimensions.py with 5 calculators" (T005)
Task: "Create prioritization/advisor.py with LLMScoreAdvisor" (T006)
Task: "Create prioritization/engine.py with PrioritizationEngine" (T007)
Task: "Create prioritization/repository.py with SqliteOpportunityRepository" (T008)
Task: "Create prioritization/service.py with PrioritizationServiceImpl" (T008)
```

---

## Parallel Example: User Story 1 Tests

```bash
# All test files can be created in parallel:
Task: "Create test_dimensions.py" (T011)
Task: "Create test_advisor.py" (T012)
Task: "Create test_engine.py" (T013)
Task: "Create test_repository.py" (T014)
Task: "Create test_service.py" (T015)
Task: "Create test_prioritization_pipeline.py" (T016)
```

---

## Parallel Example: Dimension Calculators

```bash
# All 5 calculators can be implemented in parallel:
Task: "Implement FrequencyCalculator" (T017)
Task: "Implement SeverityCalculator" (T018)
Task: "Implement SegmentImpactCalculator" (T019)
Task: "Implement RecencyCalculator" (T020)
Task: "Implement BusinessRelevanceCalculator" (T021)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T003)
2. Complete Phase 2: Foundational (T004-T009) **CRITICAL - blocks all stories**
3. Complete Phase 3: User Story 1 (T011-T027)
4. **STOP and VALIDATE**: Run quickstart.md Scenario 1 - test scoring end-to-end
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → **MVP!** (core scoring works)
3. Add User Story 2 → Test independently → Score breakdown works
4. Add User Story 4 → Test independently → Evidence traceability works
5. Add User Story 3 → Test independently → Weight config works
6. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together (Phase 1-2)
2. Once Foundational is done:
   - Developer A: User Story 1 (core pipeline + tests)
   - Developer B: User Story 2 (detail view) + User Story 4 (evidence)
   - Developer C: User Story 3 (config UI) + Polish
3. Stories integrate independently via shared service layer

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- Verify tests fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Data model constraints from `data-model.md` cited in implementing tasks:
  - Opportunity fields: opportunity_score ∈ [20,100], dimension scores ∈ [1,5], scoring_weights sum=1.0, missing_information JSON array
  - OpportunityEvidence: evidence_type enum, relevance_score ∈ [0,1]
  - Derived fields: weighted_sum, final_score, missing_information_count
- Constitution Principle II: Deterministic Scoring - Python computes final score (weighted_sum × 20)
- Constitution Principle III: Extend Don't Rewrite - all new code in `src/productsignal/prioritization/`
- Constitution Principle IV: PRD Traceability - all FRs map to PRD Feature 5 (§452-514)
- Constitution Principle V: P0-First - US1/US2/US4 are P1, US3 is P2