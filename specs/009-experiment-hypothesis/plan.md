# Implementation Plan: Experiment Hypothesis Generator

**Branch**: `009-experiment-hypothesis` | **Date**: 2026-11-30 | **Spec**: [specs/009-experiment-hypothesis/spec.md](specs/009-experiment-hypothesis/spec.md)

**Input**: Feature specification from `/specs/009-experiment-hypothesis/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

The Experiment Hypothesis Generator (P1 Feature 7) converts approved opportunity briefs into testable experiment hypotheses. It transforms validated opportunities into actionable, testable hypotheses with structured components: problem statement, hypothesis statement, suggested experiment (target segment, primary/secondary metrics, test approach, guardrails), evidence references, and full status workflow. The system uses multi-LLM provider infrastructure (Gemini, Anthropic, OpenAI) with structured output generation, evidence traceability, validation pipeline, and human-in-the-loop review workflow. The implementation extends the existing codebase with a new `experiments` package, leveraging existing multi-LLM provider infrastructure, opportunity brief generator, scoring engine, and database schema.

## Technical Context

**Language/Version**: Python 3.12+

**Primary Dependencies**: 
- Streamlit (frontend)
- Pydantic 2.x (validation)
- google-generativeai (Gemini)
- anthropic (Anthropic)
- openai (OpenAI)
- pyyaml (configuration)
- pytest (testing)
- reportlab/weasyprint (PDF export)
- jinja2 (HTML templating)

**Storage**: SQLite (WAL mode, foreign keys enabled) - existing `experiments` table in schema

**Testing**: pytest (unit, integration), FakeProvider for deterministic testing

**Target Platform**: Local desktop/server (Streamlit app)

**Project Type**: Desktop web application (Streamlit)

**Performance Goals**: 
- Hypothesis generation < 30 seconds for opportunities with up to 50 feedback items
- Evidence traceability lookup < 2 seconds
- 95% generation success rate for valid clusters

**Constraints**: 
- Single-user local MVP (no auth)
- SQLite only (no PostgreSQL)
- Multi-LLM provider via environment variables
- Temperature 0.1 for deterministic generation
- Evidence guardrails: require_evidence_references=true, max_claims_without_evidence=0

**Scale/Scope**: 
- Single-user local MVP
- ~8.5k feedback records (Kaggle dataset)
- Up to 50 feedback items per cluster for hypothesis generation
- 10 hypothesis components per experiment

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|-----------|--------|--------------|
| I. Fixed Technology Stack | ✅ PASS | Uses Streamlit, Python 3.12+, SQLite, Multi-LLM (Gemini/Anthropic/OpenAI), Sentence Transformers, FAISS |
| II. Deterministic Scoring | ✅ PASS | N/A - Hypothesis generation uses LLM for narrative, not scoring. Scoring handled by Feature 5 (completed). |
| III. Extend Don't Rewrite | ✅ PASS | Creates new `src/productsignal/experiments/` package, adds Streamlit page, uses existing `experiments` table |
| IV. PRD as Source of Truth | ✅ PASS | Maps to PRD Feature 7 (lines 545-569), uses saas.yaml experiment template |
| V. P0-First Development | ✅ PASS | Experiment Hypothesis is P1 Feature 7, depends on completed Brief Generation (Feature 6) and Scoring (Feature 5) |
| VI. Multi-LLM Provider | ✅ PASS | Uses existing provider factory `create_provider()`, configurable via environment variables |
| Evidence Traceability | ✅ PASS | FR-003, FR-004, FR-018, FR-019 enforce evidence references for every claim |
| Configuration over Code | ✅ PASS | Experiment template from saas.yaml, guardrails from saas.yaml |
| Test-First | ✅ PASS | Unit tests for hypothesis generation, validation, repository before implementation |

**GATE STATUS**: ✅ ALL CHECKS PASS - Proceed to Phase 0 Research

## Project Structure

### Documentation (this feature)

```text
specs/009-experiment-hypothesis/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
└── tasks.md             # Phase 2 output (created by /speckit.tasks)
```

### Source Code (repository root)

```text
# Option 1: Single project (DEFAULT) - ProductSignal is a monolithic Streamlit app
src/productsignal/
├── experiments/                    # NEW: Experiment Hypothesis package
│   ├── __init__.py
│   ├── models.py                   # Pydantic models (Experiment, Hypothesis, ExperimentComponent, EvidenceRef, etc.)
│   ├── engine.py                   # Hypothesis generation engine (LLM orchestration)
│   ├── repository.py               # Database operations (CRUD for experiments)
│   ├── service.py                  # Orchestration service
│   ├── validation.py               # Validation pipeline (evidence traceability, guardrails)
│   ├── prompting.py                # Prompt construction for hypothesis generation
│   └── export.py                   # Export to Markdown/PDF/HTML (P1)
├── app/pages/
│   └── 5_Experiment_Hypothesis.py  # NEW: Streamlit page for hypothesis generation/review
├── briefs/                         # Existing (Feature 6)
├── classification/                 # Existing
├── clustering/                     # Existing
├── scoring/                        # Existing (completed)
├── llm/                            # Existing (multi-provider factory)
├── config.py                       # Existing (loads saas.yaml with experiment template)
├── db/                             # Existing (schema includes experiments table)
└── models/                         # Existing (classification models)

config/
└── vibes/
    └── saas.yaml                   # Existing (contains experiment_hypothesis_template, evidence_guardrails)

tests/
├── unit/experiments/               # NEW: Unit tests for experiments package
│   ├── test_engine.py
│   ├── test_repository.py
│   ├── test_validation.py
│   ├── test_prompting.py
│   └── test_export.py
└── test_experiments_page.py        # NEW: Streamlit page tests
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `experiments/` package follows existing pattern (`briefs/`, `clustering/`, `scoring/`). Factory function in `__init__.py` follows existing pattern. Streamlit page added under `app/pages/`.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

No constitution violations - all checks pass. No complexity tracking needed.

---

## Phase 0: Research

### Research Tasks

1. **LLM Prompt Engineering for Structured Hypothesis Generation**
   - Task: Research best practices for prompting LLMs to produce structured output with hypothesis components (problem, hypothesis, experiment with target segment, primary/secondary metrics, test approach, guardrails)
   - Task: Research citation/evidence reference formatting in LLM outputs for hypothesis claims
   - Task: Research few-shot vs zero-shot for consistent hypothesis formatting

2. **Evidence Traceability & Validation Patterns**
   - Task: Research patterns for linking LLM claims to source documents (RAG-style citations) for hypothesis claims
   - Task: Research validation pipelines for LLM output quality (JSON schema, structured output) for hypothesis components
   - Task: Research guardrail enforcement for LLM outputs (max claims without evidence, evidence reference requirements)

3. **LLM Provider Integration for Structured Output**
   - Task: Research Gemini/Anthropic/OpenAI SDK capabilities for structured output (JSON mode, response_schema) for hypothesis components
   - Task: Research temperature settings for deterministic hypothesis narrative generation
   - Task: Research retry/fallback patterns across multi-provider LLM calls

4. **Streamlit UI Patterns for Document Review/Editing**
   - Task: Research Streamlit patterns for document editing with version history
   - Task: Research Streamlit components for evidence traceability UI (clickable references)
   - Task: Research export patterns (Markdown/PDF/HTML) in Streamlit

5. **Database Patterns for Versioned Documents**
   - Task: Research SQLite patterns for document versioning (JSON storage, audit trails)
   - Task: Research foreign key relationships for experiment→opportunity_brief→opportunity traceability

### Research Output

All research findings will be consolidated in `research.md` with:
- **Decision**: What was chosen
- **Rationale**: Why chosen
- **Alternatives considered**: What else evaluated

---

## Phase 1: Design & Contracts

### Data Model (`data-model.md`)

Entities to define:

1. **Experiment** - Core experiment entity
   - Fields: experiment_id, opportunity_id, opportunity_brief_id, product_id, status, problem_statement, hypothesis_statement, experiment_components (JSON), evidence_references (JSON), version_history (JSON), generated_at, updated_at, version
   - Status enum: `draft`, `reviewed`, `approved`, `archived`
   - Version history: JSON array of {timestamp, user, changes}

2. **ExperimentComponent** - Individual component within experiment
   - Fields: component_type (problem_statement, hypothesis, target_segment, primary_metric, secondary_metrics, test_approach, guardrails), content, evidence_refs, is_fact, assumptions, is_suggested (bool), actual_value (for actual results)

3. **EvidenceReference** - Link from hypothesis claim to feedback
   - Fields: feedback_id, quote, supports (problem|hypothesis|metric|guardrail), relevance_score

4. **ExperimentGenerationRequest** - Input to generation engine
   - Fields: opportunity_brief_id, temperature, max_tokens, include_evidence

5. **ValidationResult** - Output of validation pipeline
   - Fields: is_valid, unsupported_claims, missing_components, evidence_coverage, fact_assumption_ratio

6. **ActualResults** - Recorded experiment outcomes
   - Fields: experiment_id, actual_metrics (JSON), recorded_at, recorded_by

### Contracts (`contracts/`)

Since this is an internal Streamlit application with no external API, contracts focus on:

1. **Internal Service Contracts** (Python interfaces):
   - `ExperimentEngine.generate(request: ExperimentGenerationRequest) -> Experiment`
   - `ExperimentRepository.create/get/update/delete`
   - `ExperimentService.generate_and_store/approve/archive/record_results`
   - `ValidationPipeline.validate(experiment) -> ValidationResult`
   - `ExperimentExporter.export(experiment, format) -> bytes`

2. **Streamlit Page Contract** (UI state):
   - Session state keys for generation workflow
   - Callbacks for generate/review/approve/archive/record_results actions

3. **Configuration Contract** (from saas.yaml):
   - `experiment_hypothesis_template`: list of component definitions
   - `evidence_guardrails`: require_evidence_references, max_claims_without_evidence, distinguish_facts_from_assumptions

### Quickstart Guide (`quickstart.md`)

Validation scenarios for end-to-end testing:

1. **Prerequisites**: 
   - Run database migrations (if any)
   - Set environment variables (LLM_PROVIDER, API keys)
   - Have approved opportunity brief with cluster evidence

2. **Generate Hypothesis**:
   - Navigate to Experiment Hypothesis page
   - Select approved opportunity brief
   - Click "Generate Hypothesis"
   - Verify all components populated with evidence references

3. **Review & Approve**:
   - Edit hypothesis statement if needed
   - Click "Review" → status changes to "reviewed"
   - Click "Approve" → status changes to "approved", timestamp recorded
   - Click "Archive" → status "archived", hidden from active list

3. **Record Actual Results**:
   - After experiment runs, record actual metrics
   - Verify suggested vs actual metrics clearly distinguished

4. **Export** (P1):
   - Export approved hypothesis as Markdown
   - Export as PDF
   - Export as HTML

4. **Edge Cases**:
   - Generate hypothesis for opportunity with no evidence → clear error
   - Generate with conflicting evidence → mixed perspectives reflected
   - LLM unavailable → clear error, retry option, draft preserved

---

## Phase 2: Implementation Tasks (for `/speckit.tasks`)

High-level task breakdown (to be expanded by `/speckit.tasks`):

1. **Data Models** (`src/productsignal/experiments/models.py`)
2. **Prompting** (`src/productsignal/experiments/prompting.py`)
3. **Generation Engine** (`src/productsignal/experiments/engine.py`)
4. **Validation Pipeline** (`src/productsignal/experiments/validation.py`)
5. **Repository** (`src/productsignal/experiments/repository.py`)
7. **Service Layer** (`src/productsignal/experiments/service.py`)
8. **Export Module** (`src/productsignal/experiments/export.py`)
8. **Streamlit Page** (`src/productsignal/app/pages/5_Experiment_Hypothesis.py`)
9. **Unit Tests** (`tests/unit/experiments/`)
10. **Integration Tests** (`tests/test_experiments_page.py`)

---

## Re-evaluation Gates

- **Post-Phase 0**: Research.md complete, all NEEDS CLARIFICATION resolved
- **Post-Phase 1**: data-model.md, contracts/, quickstart.md complete, Constitution Check re-verified
- **Post-Phase 2**: tasks.md generated, all tasks traceable to spec requirements
- **Implementation**: All tests pass, Constitution Check passes, feature integrated