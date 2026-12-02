# Implementation Plan: Opportunity Scoring

**Branch**: `003-opportunity-scoring` | **Date**: 2026-11-27 | **Spec**: [specs/003-opportunity-scoring/spec.md](specs/003-opportunity-scoring/spec.md)

**Input**: Feature specification from `/specs/003-opportunity-scoring/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Implement deterministic Opportunity Scoring — the core "Opportunity Prioritization" step (PRD §8, step 12) that ranks problem clusters by a transparent, evidence-backed score. This unblocks Opportunity Brief Generation (P0 Feature 9).

**Technical Approach**: 
- Build a `PrioritizationEngine` that reads cluster metadata, computes 5 dimension scores (1-5 each) using deterministic rules, applies vibe-config weights, and outputs a final score (20-100)
- LLM provides recommended scores + explanations per dimension; Python computes final weighted score
- Results persisted to existing `opportunities` table with full transparency (raw inputs, dimension scores, weights, calculation steps, final score)
- New Streamlit page for viewing ranked opportunities with score breakdowns and evidence traceability

## Technical Context

**Language/Version**: Python 3.12+ (project uses 3.14.7)

**Primary Dependencies**: 
- `streamlit==1.67.0` (existing)
- `pydantic==2.14.3` (existing) 
- `sqlite3` (stdlib; existing)
- `pandas==3.1.1` (existing, for data manipulation)
- `numpy` (via pandas/sentence-transformers; existing)

**Storage**: SQLite (existing `productsignal.db` with `opportunities`, `opportunity_evidence`, `clusters`, `cluster_feedback` tables already created per schema.sql)

**Testing**: `pytest==9.2.0` (existing); unit tests for scoring engine, dimension calculators, LLM integration; integration test for full pipeline

**Target Platform**: Local development (macOS/Linux); Streamlit web UI

**Project Type**: Desktop application (Streamlit) with embedded ML pipeline

**Performance Goals**: 
- Scoring 50 clusters in under 5 seconds (SC-001)
- Deterministic calculation: identical inputs → identical scores (SC-002, SC-008)
- Score range validation: all outputs 20-100 (SC-003)

**Constraints**: 
- Constitution Principle II: Deterministic Scoring — Python computes final score, never LLM
- Constitution Principle I: Fixed Stack — Streamlit, Python, SQLite, local Ollama
- Constitution Principle III: Extend Don't Rewrite — new `prioritization/` package, new Streamlit page
- Constitution Principle IV: PRD Traceability — all FRs map to PRD Feature 5
- Constitution Principle V: P0-First — this is the current blocking P0 feature
- No paid APIs; local inference only; single-user MVP

**Scale/Scope**: 
- Target: 50 clusters max (vibe config `max_clusters`)
- Cluster metadata inputs: feedback_count, severity_distribution, segment_distribution, first/last observed dates, related_product_areas
- 5 dimensions × 50 clusters = 250 dimension scores per run

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|-----------|-------|--------|
| I. Fixed Technology Stack | Uses Streamlit, Python, SQLite, local Ollama for LLM recommendations | ✅ Pass |
| II. Deterministic Scoring | Python computes final score (weighted sum × 20); LLM only recommends dimension scores | ✅ Pass |
| III. Extend, Don't Rewrite | New `prioritization/` package; new Streamlit page; no existing module modified | ✅ Pass |
| IV. PRD as Source of Truth | All FRs trace to PRD Feature 5 (§452-514); weights match §5.59; formula matches §5.71-5.77 | ✅ Pass |
| V. P0-First Development | This IS the current blocking P0 feature (Feature 8 in §16) | ✅ Pass |
| Tech Stack Constraints | No paid APIs, no external DB, local Ollama, single-user | ✅ Pass |
| Development Workflow | Spec-driven; test-first for new package; config-over-code (vibe weights); evidence traceability via opportunity_evidence links | ✅ Pass |

**No violations. Gate passes.**

## Project Structure

### Documentation (this feature)

```text
specs/003-opportunity-scoring/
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
├── prioritization/              # NEW PACKAGE
│   ├── __init__.py
│   ├── dimensions.py            # Dimension score calculators (frequency, severity, segment, recency, business)
│   ├── engine.py                # PrioritizationEngine: orchestrates dimension calc → LLM → final score
│   ├── repository.py            # Opportunity/OpportunityEvidence CRUD
│   ├── service.py               # PrioritizationService: run_scoring, get_opportunities, review/approve
│   ├── naming.py                # LLM-based score rationale generation
│   └── models.py                # Pydantic models for requests/responses/internal
├── app/
│   └── pages/
│       └── 5_Opportunity_Scoring.py    # NEW Streamlit page
├── config.py                    # EXISTING — reads vibe scoring weights
└── db/
    └── schema.sql               # EXISTING — opportunities, opportunity_evidence tables already defined
tests/
├── unit/
│   ├── test_dimensions.py
│   ├── test_engine.py
│   ├── test_repository.py
│   └── test_service.py
└── integration/
    └── test_prioritization_pipeline.py
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `prioritization` package follows existing pattern (`classification/`, `clustering/`, `ingestion/`, `product_context/`).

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
| Dimension score mapping rules | Define how cluster metadata maps to 1-5 scores for each dimension (frequency count thresholds, severity distribution weighting, segment concentration, recency decay, business relevance signals) |
| LLM prompt design for score rationale | Design prompt for LLM to recommend dimension scores with explanations, using cluster metadata as context |
| Tie-breaking strategy | Define consistent tie-breaking when opportunities have identical final scores |
| Missing data handling | Define how each dimension handles missing/partial cluster metadata (default scores vs. flagged) |
| Evidence linking strategy | How to populate `opportunity_evidence` linking opportunities to supporting feedback/cluster metadata |

### Research Output

Will be consolidated in `research.md` with decisions, rationale, and alternatives.

---

## Phase 1: Design & Contracts

### Data Model (`data-model.md`)

Entities from spec:
- **Opportunity**: opportunity_score, frequency_score, severity_score, segment_impact_score, recency_score, business_relevance_score, scoring_weights (JSON), scoring_rationale, missing_information (JSON array), status
- **OpportunityEvidence**: evidence_type, relevance_score, note, links to feedback/cluster
- **Cluster** (existing): provides metadata inputs

### Contracts (`contracts/`)

Internal interfaces (Python protocols/classes):
- `DimensionCalculator` — `calculate(cluster_metadata) -> DimensionScore`
- `LLMScoreAdvisor` — `advise(cluster_metadata) -> List[DimensionRecommendation]`
- `PrioritizationEngine` — `score_clusters(clusters) -> List[OpportunityScore]`
- `OpportunityRepository` — CRUD for Opportunity, OpportunityEvidence
- `PrioritizationService` — `run_scoring()`, `get_opportunities()`, `review_opportunity()`

### Quickstart (`quickstart.md`)

Runnable validation scenarios:
1. Start with active product + clusters (run ingestion → classification → clustering first)
2. Run scoring via CLI or Streamlit page
3. Verify opportunities created in DB with correct scores
4. Open Streamlit page → see ranked list with score breakdowns
5. Click opportunity → see dimension breakdown with raw inputs
6. Test weight override → verify ranking changes
7. Test missing data handling → verify flags appear

---

*Plan generated by `/speckit.plan`. Next: Execute Phase 0 research, then Phase 1 design.*