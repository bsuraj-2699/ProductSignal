---
description: "Task list for Problem Clustering feature implementation"
---

# Tasks: Problem Clustering

**Input**: Design documents from `/specs/001-problem-clustering/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Test tasks included per user story for independent validation

**Organization**: Tasks grouped by user story to enable independent implementation and testing

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and dependency management

- [x] T001 Add `faiss-cpu` to `pyproject.toml` dependencies and install
- [x] T002 Create `src/productsignal/clustering/` package directory structure
- [x] T003 [P] Create `tests/unit/clustering/` directory for unit tests

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [x] T004 [P] Create `src/productsignal/clustering/models.py` with Pydantic models (ClusterCreate, ClusterUpdate, ClusterFeedbackCreate, ClusteringConfigRequest, ClusteringResultResponse, ClusterListResponse, ClusterDetailResponse, ClusterMemberResponse, MergeClustersRequest, SplitClusterRequest, MoveFeedbackRequest) per `contracts/models.py` and `data-model.md` Entity.Cluster/ClusterFeedback fields
- [x] T005 [P] Create `src/productsignal/clustering/embeddings.py` implementing `EmbeddingProvider` protocol with `SentenceTransformersEmbeddingProvider` class per `contracts/embedding_provider.py` (FR-001, FR-017)
- [x] T006 [P] Create `src/productsignal/clustering/similarity.py` implementing `VectorIndex` protocol with `FaissVectorIndex` class per `contracts/vector_index.py` (FR-002)
- [x] T007 [P] Create `src/productsignal/clustering/algorithm.py` implementing `ClusteringAlgorithm` protocol with `ThresholdGraphClustering` class per `contracts/clustering_algorithm.py` (FR-003, FR-004, FR-005, FR-006)
- [x] T008 [P] Create `src/productsignal/clustering/repository.py` implementing `ClusterRepository` protocol with `SqliteClusterRepository` class per `contracts/cluster_repository.py` (FR-007, FR-008, FR-011, FR-012, FR-013, FR-014, FR-015, FR-016)
- [x] T009 [P] Create `src/productsignal/clustering/naming.py` implementing `ClusterNamer` protocol with `LLMClusterNamer` class per `contracts/cluster_namer.py` (FR-007: problem_title, problem_description)
- [x] T010 Create `src/productsignal/clustering/service.py` implementing `ClusteringService` protocol with `ClusteringServiceImpl` class per `contracts/clustering_service.py` (orchestrates FR-001 through FR-018)

**Checkpoint**: Foundation ready - all clustering core components implemented and unit-testable independently

---

## Phase 3: User Story 1 - Group Similar Feedback into Problem Clusters (Priority: P1) 🎯 MVP

**Goal**: Execute full clustering pipeline: fetch classified feedback → generate embeddings → cluster via threshold graph → name clusters via LLM → persist to database

**Independent Test**: Import Kaggle dataset, run classification, run clustering, verify semantically similar feedback (e.g., "dashboard loads slowly", "reports take forever") grouped into cluster "Platform Performance" with correct count, representatives, source distribution

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T011 [P] [US1] Create `tests/unit/clustering/test_embeddings.py` with unit tests for `SentenceTransformersEmbeddingProvider.generate()` and `FakeEmbeddingProvider` per `contracts/embedding_provider.py`
- [ ] T012 [P] [US1] Create `tests/unit/clustering/test_similarity.py` with unit tests for `FaissVectorIndex.add/search` and `FakeVectorIndex` per `contracts/vector_index.py`
- [ ] T013 [P] [US1] Create `tests/unit/clustering/test_algorithm.py` with unit tests for `ThresholdGraphClustering.cluster()` and `FakeClusteringAlgorithm` per `contracts/clustering_algorithm.py` (FR-003, FR-004, FR-005, FR-006)
- [ ] T014 [P] [US1] Create `tests/unit/clustering/test_repository.py` with unit tests for `SqliteClusterRepository` CRUD and `FakeClusterRepository` per `contracts/cluster_repository.py` (FR-007, FR-008, FR-011, FR-012, FR-013, FR-014, FR-015, FR-016)
- [ ] T015 [P] [US1] Create `tests/unit/clustering/test_naming.py` with unit tests for `LLMClusterNamer.generate()` and `FakeClusterNamer` per `contracts/cluster_namer.py`
- [ ] T016 [P] [US1] Create `tests/unit/clustering/test_service.py` with unit tests for `ClusteringServiceImpl.run_clustering()` and `FakeClusteringService` per `contracts/clustering_service.py`
- [ ] T017 [US1] Create `tests/integration/clustering/test_clustering_pipeline.py` with integration test for full pipeline (requires Ollama + classified feedback)

### Implementation for User Story 1

- [x] T018 [P] [US1] Implement `SentenceTransformersEmbeddingProvider.generate()` in `src/productsignal/clustering/embeddings.py` (FR-001, FR-017) - depends on T005, T011
- [x] T019 [P] [US1] Implement `FaissVectorIndex.add/search/save/load` in `src/productsignal/clustering/similarity.py` (FR-002) - depends on T006, T012
- [x] T020 [US1] Implement `ThresholdGraphClustering.cluster()` in `src/productsignal/clustering/algorithm.py` (FR-003, FR-004, FR-005, FR-006) - depends on T007, T013, T019
- [x] T021 [US1] Implement `SqliteClusterRepository` all methods in `src/productsignal/clustering/repository.py` (FR-007, FR-008, FR-011, FR-012, FR-013, FR-014, FR-015, FR-016) - depends on T008, T014
- [x] T022 [US1] Implement `LLMClusterNamer.generate()` in `src/productsignal/clustering/naming.py` (FR-007: problem_title, problem_description) - depends on T009, T015
- [x] T023 [US1] Implement `ClusteringServiceImpl.run_clustering()` in `src/productsignal/clustering/service.py` (orchestrates FR-001 through FR-018) - depends on T010, T018, T020, T021, T022, T016
- [x] T024 [US1] Add progress callback support to `ClusteringServiceImpl.run_clustering()` for UI progress updates (FR-018) - depends on T023
- [x] T025 [US1] Wire clustering service into Streamlit app entry point - add import and initialization in `src/productsignal/app/Home.py` - depends on T023

**Checkpoint**: User Story 1 complete - can run clustering end-to-end and verify clusters in database

---

## Phase 4: User Story 2 - Inspect Cluster Evidence (Priority: P1)

**Goal**: Build Streamlit UI page to view cluster list and drill into cluster details with member feedback

**Independent Test**: Click a cluster and see all 15 original feedback texts with metadata; verify representative comments match `is_representative=true` in `cluster_feedback`

### Tests for User Story 2

- [ ] T026 [P] [US2] Create `tests/unit/clustering/test_ui_clusters.py` with tests for cluster list rendering and detail view data structure

### Implementation for User Story 2

- [x] T027 [US2] Create `src/productsignal/app/pages/3_Problem_Clustering.py` Streamlit page with cluster list view (FR-009) - depends on T023, T025
- [x] T028 [US2] Implement cluster list display: problem_title, feedback_count, cluster_confidence, status, source_distribution summary - depends on T027
- [x] T029 [US2] Implement cluster detail view: click cluster → show all member feedback with original text, source, created_at, customer_segment, similarity_score, is_representative badge (FR-010) - depends on T027, T028
- [x] T030 [US2] Add "Run Clustering" button with progress bar using service progress_callback (FR-018) - depends on T024, T027
- [x] T031 [US2] Add empty state handling (no clusters, no classified feedback) - depends on T027
- [x] T032 [US2] Add sidebar navigation to Problem Clustering page in `src/productsignal/app/Home.py` - depends on T027

**Checkpoint**: User Story 2 complete - can view and inspect clusters with full evidence traceability

---

## Phase 5: User Story 3 - Configure Clustering Sensitivity (Priority: P2)

**Goal**: Allow users to adjust similarity threshold and re-run clustering from the UI

**Independent Test**: Change threshold in vibe config from 0.75 to 0.85, re-run clustering, observe fewer tighter clusters

### Tests for User Story 3

- [ ] T033 [P] [US3] Create `tests/unit/clustering/test_config.py` with tests for threshold override behavior

### Implementation for User Story 3

- [x] T034 [US3] Add clustering configuration sidebar/expander in `3_Problem_Clustering.py` with similarity_threshold slider (0.5-0.95), min_cluster_size input, max_clusters input - depends on T027
- [x] T035 [US3] Wire config overrides to `ClusteringServiceImpl.run_clustering()` parameters - depends on T024, T034
- [x] T036 [US3] Add "Re-run with Current Settings" button that triggers clustering with UI-specified params - depends on T034, T035
- [x] T037 [US3] Display current active vibe config values as defaults in UI - depends on T034

**Checkpoint**: User Story 3 complete - can adjust clustering granularity from UI

---

## Phase 6: User Story 4 - Manual Cluster Correction (Priority: P2)

**Goal**: Implement merge, split, and move operations with automatic metadata recomputation

**Independent Test**: Select two clusters → merge → verify feedback reassigned, source status='merged', target counts updated; split cluster → verify new cluster created with subset, original status='split'

### Tests for User Story 4

- [ ] T038 [P] [US4] Create `tests/unit/clustering/test_corrections.py` with tests for merge, split, move operations via `SqliteClusterRepository` and `ClusteringServiceImpl`

### Implementation for User Story 4

- [x] T039 [US4] Add cluster selection (checkboxes) in cluster list view in `3_Problem_Clustering.py` - depends on T027
- [x] T040 [US4] Implement "Merge Selected Clusters" action: modal to choose target cluster → calls `ClusteringServiceImpl.merge_clusters()` → refresh view (FR-011, FR-014, FR-015) - depends on T023, T027, T039
- [x] T041 [US4] Implement "Split Cluster" action in detail view: checkboxes on feedback rows → "Split Selection" button → modal for new title/description → calls `ClusteringServiceImpl.split_cluster()` → refresh (FR-013, FR-014, FR-015) - depends on T023, T029, T039
- [x] T042 [US4] Implement "Move Feedback" action in detail view: select feedback → "Move to Cluster" dropdown → calls `ClusteringServiceImpl.move_feedback()` → refresh both clusters (FR-012, FR-014) - depends on T023, T029
- [x] T043 [US4] Add confirmation dialogs for all destructive operations (merge, split, move) - depends on T040, T041, T042
- [x] T044 [US4] Ensure metadata recomputation triggers on all corrections (feedback_count, distributions, dates, confidence) per `data-model.md` Cluster derived fields - depends on T040, T041, T042, T021

**Checkpoint**: User Story 4 complete - can manually correct clusters with persisted changes

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Improvements affecting multiple user stories

- [ ] T045 [P] Add docstrings and type hints to all new clustering modules
- [ ] T046 [P] Add error handling and user-facing error messages in Streamlit page (try/except with st.error)
- [ ] T047 [P] Run quickstart.md Scenario 1 (Full Pipeline) validation
- [ ] T048 [P] Run quickstart.md Scenario 2 (Threshold Sensitivity) validation
- [ ] T049 [P] Run quickstart.md Scenario 3 (Merge) validation
- [ ] T050 [P] Run quickstart.md Scenario 4 (Split) validation
- [ ] T051 [P] Run quickstart.md Scenario 5 (Move) validation
- [ ] T052 [P] Run quickstart.md Scenario 6 (Re-run Archive) validation
- [ ] T053 [P] Run quickstart.md Scenario 7 (High Threshold) validation
- [ ] T054 [P] Run quickstart.md Scenario 8 (Performance) validation - target <60s for 500 records
- [ ] T055 Run all unit tests: `pytest tests/unit/clustering/ -v`
- [ ] T056 Run integration test: `pytest tests/integration/clustering/ -v` (requires Ollama)
- [ ] T057 Update STATUS.md with Problem Clustering implementation status (Done/Partial)
- [ ] T058 [P] Add clustering to product workflow diagram in `src/productsignal/app/Home.py`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational (Phase 2) - core pipeline
- **User Story 2 (Phase 4)**: Depends on User Story 1 (needs clusters to view) + Foundational
- **User Story 3 (Phase 5)**: Depends on User Story 1 + Foundational (configures pipeline)
- **User Story 4 (Phase 6)**: Depends on User Story 2 (needs cluster detail view) + Foundational
- **Polish (Phase 7)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P1)**: Requires User Story 1 clusters to exist - Can start after US1 core pipeline works
- **User Story 3 (P2)**: Requires User Story 1 pipeline - Can start after US1 core pipeline works
- **User Story 4 (P2)**: Requires User Story 2 detail view - Can start after US2 detail view works

### Within Each User Story

- Tests (if included) MUST be written and FAIL before implementation
- Models/Contracts (Phase 2) before Services
- Services before UI
- Core implementation before integration
- Story complete before moving to next priority

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel (T001, T003)
- All Foundational tasks marked [P] can run in parallel (T004-T009)
- All US1 test tasks marked [P] can run in parallel (T011-T016)
- All US1 model/contract implementations marked [P] can run in parallel (T018, T019)
- US2, US3, US4 can be worked on in parallel after US1 core pipeline works
- All Polish validation tasks marked [P] can run in parallel (T047-T054)

---

## Parallel Example: Foundational Phase (Phase 2)

```bash
# All these can run in parallel - different files, no dependencies:
Task: "Create clustering/models.py with Pydantic models" (T004)
Task: "Create clustering/embeddings.py with SentenceTransformersEmbeddingProvider" (T005)
Task: "Create clustering/similarity.py with FaissVectorIndex" (T006)
Task: "Create clustering/algorithm.py with ThresholdGraphClustering" (T007)
Task: "Create clustering/repository.py with SqliteClusterRepository" (T008)
Task: "Create clustering/naming.py with LLMClusterNamer" (T009)
```

---

## Parallel Example: User Story 1 Tests

```bash
# All test files can be created in parallel:
Task: "Create test_embeddings.py" (T011)
Task: "Create test_similarity.py" (T012)
Task: "Create test_algorithm.py" (T013)
Task: "Create test_repository.py" (T014)
Task: "Create test_naming.py" (T015)
Task: "Create test_service.py" (T016)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T003)
2. Complete Phase 2: Foundational (T004-T010) **CRITICAL - blocks all stories**
3. Complete Phase 3: User Story 1 (T011-T025)
4. **STOP and VALIDATE**: Run quickstart.md Scenario 1 - test clustering end-to-end
5. Deploy/demo if ready

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → **MVP!** (core clustering works)
3. Add User Story 2 → Test independently → Evidence inspection works
4. Add User Story 3 → Test independently → Sensitivity config works
5. Add User Story 4 → Test independently → Manual corrections work
6. Each story adds value without breaking previous stories

### Parallel Team Strategy

With multiple developers:

1. Team completes Setup + Foundational together (Phase 1-2)
2. Once Foundational is done:
   - Developer A: User Story 1 (core pipeline + tests)
   - Developer B: User Story 2 (UI list/detail) + User Story 3 (config UI)
   - Developer C: User Story 4 (corrections UI) + Polish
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
  - Cluster fields: problem_title (≤80), problem_description (≤300), feedback_count (≥0), cluster_confidence [0,1], status enum
  - ClusterFeedback: similarity_score [0,1], composite PK (cluster_id, feedback_id)
  - Derived fields recomputed on corrections (T044)
- Constitution Principle III: Extend don't rewrite - all new code in `src/productsignal/clustering/`
- Constitution Principle IV: PRD traceability - all FRs map to PRD Feature 4