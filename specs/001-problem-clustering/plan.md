# Implementation Plan: Problem Clustering

**Branch**: `001-problem-clustering` | **Date**: 2026-11-26 | **Spec**: [specs/001-problem-clustering/spec.md](specs/001-problem-clustering/spec.md)

**Input**: Feature specification from `/specs/001-problem-clustering/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Implement Problem Clustering — the core "Problem Discovery" step (PRD §8, step 10) that groups semantically similar classified feedback into recurring problem clusters. This unblocks Opportunity Scoring (P0 Feature 8) and Opportunity Brief Generation (P0 Feature 9).

**Technical Approach**: 
- Generate embeddings for classified feedback using Sentence Transformers (`all-MiniLM-L6-v2`, 384-dim)
- Use FAISS for efficient in-memory similarity search (cosine similarity)
- Apply hierarchical agglomerative clustering with configurable threshold (default 0.75 from vibe config)
- Select representative feedback via centroid method (closest to cluster center)
- Persist clusters and assignments to existing `clusters` and `cluster_feedback` tables
- Build Streamlit UI page for cluster exploration and manual correction (merge/split/reassign)

## Technical Context

**Language/Version**: Python 3.12+ (project uses 3.14.7)

**Primary Dependencies**: 
- `sentence-transformers==6.3.0` (already in pyproject.toml)
- `faiss-cpu` (to be added; FAISS for vector similarity search)
- `scikit-learn==1.9.1` (already in pyproject.toml; for clustering utilities)
- `streamlit==1.67.0` (existing)
- `pydantic==2.14.3` (existing)
- `sqlite3` (stdlib; existing)

**Storage**: SQLite (existing `productsignal.db` with `clusters` and `cluster_feedback` tables already created per schema.sql)

**Testing**: `pytest==9.2.0` (existing); unit tests for embedding generation, clustering algorithm, cluster persistence; integration test for full pipeline

**Target Platform**: Local development (macOS/Linux); Streamlit web UI

**Project Type**: Desktop application (Streamlit) with embedded ML pipeline

**Performance Goals**: 
- Embedding generation: ~500 records in <30 seconds
- Clustering (similarity search + grouping): <30 seconds for 500 records
- Total pipeline: <60 seconds (SC-001)
- Memory: <2GB for 500 embeddings (384-dim float32 ≈ 0.75MB)

**Constraints**: 
- Constitution Principle I: Fixed stack — no external vector DB service (FAISS embedded only)
- Constitution Principle III: Extend don't rewrite — new `src/productsignal/clustering/` package, new Streamlit page
- Constitution Principle IV: PRD traceability — all requirements map to PRD Feature 4
- Constitution Principle V: P0-first — this is the current blocking P0 feature
- No paid APIs; local inference only
- Single-user MVP; no auth

**Scale/Scope**: 
- Target: 500 feedback records (PRD §13.1)
- Max clusters: 50 (vibe config default)
- Min cluster size: 2 (vibe config default)
- Similarity threshold: 0.75 (vibe config default)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|-----------|-------|--------|
| I. Fixed Technology Stack | Uses Streamlit, Python, SQLite, Sentence Transformers, FAISS (embedded) | ✅ Pass |
| II. Deterministic Scoring | N/A — clustering is not scoring; scoring is separate P0 feature | ✅ N/A |
| III. Extend, Don't Rewrite | New `clustering/` package; new Streamlit page; no existing module modified | ✅ Pass |
| IV. PRD as Source of Truth | All FRs trace to PRD Feature 4 (§407-450); schema matches §12 | ✅ Pass |
| V. P0-First Development | This IS the current P0 feature in progress | ✅ Pass |
| Tech Stack Constraints | No paid APIs, no external DB, FAISS embedded, no auth | ✅ Pass |
| Development Workflow | Spec-driven; test-first for new package; config-over-code (vibe params); evidence traceability via cluster_feedback links | ✅ Pass |

**No violations. Gate passes.**

## Project Structure

### Documentation (this feature)

```text
specs/001-problem-clustering/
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
├── clustering/                    # NEW PACKAGE
│   ├── __init__.py
│   ├── embeddings.py             # Embedding generation (Sentence Transformers)
│   ├── similarity.py             # FAISS index + similarity search
│   ├── algorithm.py              # Clustering logic (threshold-based grouping)
│   ├── repository.py             # Cluster/ClusterFeedback CRUD
│   ├── service.py                # Orchestration: embed → cluster → persist
│   ├── naming.py                 # LLM-based cluster title/description generation
│   └── models.py                 # Pydantic models for Cluster, ClusterFeedback
├── app/
│   └── pages/
│       └── 3_Problem_Clustering.py    # NEW Streamlit page
├── config.py                     # EXISTING — reads vibe clustering config
└── db/
    └── schema.sql                # EXISTING — clusters, cluster_feedback tables already defined
tests/
├── unit/
│   ├── test_embeddings.py
│   ├── test_similarity.py
│   ├── test_algorithm.py
│   └── test_repository.py
└── integration/
    └── test_clustering_pipeline.py
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `clustering` package follows existing pattern (`classification/`, `ingestion/`, `product_context/`).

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
| FAISS vs ChromaDB for embedded vector search | Compare FAISS (in-memory, fast, no persistence) vs ChromaDB (persistent, more features) for 500-record MVP |
| Clustering algorithm choice | Evaluate: threshold-based graph clustering vs HDBSCAN vs agglomerative for "similarity ≥ threshold" grouping |
| LLM-based cluster naming | Design prompt for generating problem_title/description from representative feedback |
| Embedding batch size optimization | Determine optimal batch size for M1/M2 Mac memory/performance |
| Incremental clustering strategy | How to handle new feedback after initial clustering (assign to existing vs full re-run) |

### Research Output

Will be consolidated in `research.md` with decisions, rationale, and alternatives.

---

## Phase 1: Design & Contracts

### Data Model (`data-model.md`)

Entities from spec:
- **Cluster**: problem_title, problem_description, feedback_count, source_distribution (JSON), segment_distribution (JSON), first_observed_at, last_observed_at, related_product_areas (JSON), cluster_confidence (0-1), status (active/merged/split/archived), created_at, updated_at
- **ClusterFeedback**: cluster_id, feedback_id, similarity_score (0-1), is_representative (bool), assigned_at
- **Feedback** (existing): embedding vector storage decision (separate .npy file vs BLOB in DB vs FAISS index persistence)

### Contracts (`contracts/`)

Internal interfaces (Python protocols/classes):
- `EmbeddingProvider` — `generate_embeddings(texts: List[str]) -> np.ndarray`
- `VectorIndex` — `add(embeddings, ids)`, `search(query, k) -> (distances, indices)`, `save/load(path)`
- `ClusteringAlgorithm` — `cluster(embeddings, threshold, min_size, max_clusters) -> List[ClusterAssignment]`
- `ClusterRepository` — CRUD for Cluster, ClusterFeedback
- `ClusterNamer` — `generate_title_description(representative_texts) -> (title, description)`

### Quickstart (`quickstart.md`)

Runnable validation:
1. Start with active product + classified feedback (run ingestion + classification first)
2. Run clustering via CLI or Streamlit page
3. Verify clusters created in DB with correct metadata
4. Open Streamlit page → see cluster list with counts
5. Click cluster → see member feedback with original text
6. Test manual merge/split/reassign
7. Re-run with different threshold → verify granularity change

---

*Plan generated by `/speckit.plan`. Next: Execute Phase 0 research, then Phase 1 design.*