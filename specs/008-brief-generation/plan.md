# Implementation Plan: Opportunity Brief Generation

**Branch**: `008-brief-generation` | **Date**: 2026-11-30 | **Spec**: [specs/008-brief-generation/spec.md](specs/008-brief-generation/spec.md)

**Input**: Feature specification from `/specs/008-brief-generation/spec.md`

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Opportunity Brief Generation (P0 Feature 9) transforms scored opportunities into structured, evidence-backed briefs with 10 analytical sections. The system uses multi-LLM providers (Gemini, Anthropic, OpenAI) to generate narrative briefs from scored opportunities and their associated cluster evidence, with strict evidence traceability, validation pipeline, and human-in-the-loop review workflow. The implementation extends the existing codebase with a new `briefs` package, leveraging existing multi-LLM provider infrastructure, scoring engine, clustering, and database schema.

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

**Storage**: SQLite (WAL mode, foreign keys enabled) - existing `briefs` table in schema

**Testing**: pytest (unit, integration), FakeProvider for deterministic testing

**Target Platform**: Local desktop/server (Streamlit app)

**Project Type**: Desktop web application (Streamlit)

**Performance Goals**: 
- Brief generation < 60 seconds for up to 100 feedback items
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
- Up to 100 feedback items per cluster
- 10 brief sections per opportunity

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|-----------|--------|--------------|
| I. Fixed Technology Stack | ✅ PASS | Uses Streamlit, Python 3.12+, SQLite, Multi-LLM (Gemini/Anthropic/OpenAI), Sentence Transformers, FAISS |
| II. Deterministic Scoring | ✅ PASS | N/A - Brief generation uses LLM for narrative, not scoring. Scoring is handled by Feature 5 (completed). |
| III. Extend Don't Rewrite | ✅ PASS | Creates new `src/productsignal/briefs/` package, adds Streamlit page, uses existing `briefs` table |
| IV. PRD as Source of Truth | ✅ PASS | Maps to PRD Feature 6 (lines 516-543), uses saas.yaml brief sections and evidence_guardrails |
| V. P0-First Development | ✅ PASS | Brief Generation is P0 Feature 9, depends on completed Scoring (Feature 5) and Clustering (Feature 4) |
| VI. Multi-LLM Provider | ✅ PASS | Uses existing provider factory `create_provider()`, configurable via environment variables |
| Evidence Traceability | ✅ PASS | FR-003, FR-005, FR-016, FR-017 enforce evidence references for every claim |
| Configuration over Code | ✅ PASS | Section structure from saas.yaml, guardrails from saas.yaml |
| Test-First | ✅ PASS | Unit tests for brief generation, validation, repository required before implementation |

**GATE STATUS**: ✅ ALL CHECKS PASS - Proceed to Phase 0 Research

## Project Structure

### Documentation (this feature)

```text
specs/008-brief-generation/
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
├── briefs/                    # NEW: Brief generation package
│   ├── __init__.py
│   ├── models.py              # Pydantic models (Brief, BriefSection, EvidenceRef, etc.)
│   ├── engine.py              # Brief generation engine (LLM orchestration)
│   ├── repository.py          # Database operations (CRUD for briefs)
│   ├── service.py             # Orchestration service
│   ├── validation.py          # Validation pipeline (evidence traceability, guardrails)
│   ├── prompting.py           # Prompt construction for brief generation
│   └── export.py              # Export to Markdown/PDF/HTML (P1)
├── app/pages/
│   └── 4_Opportunity_Briefs.py  # NEW: Streamlit page for brief generation/review
├── classification/            # Existing
├── clustering/                # Existing
├── scoring/                   # Existing (completed)
├── llm/                       # Existing (multi-provider factory)
├── config.py                  # Existing (loads saas.yaml with brief sections)
├── db/                        # Existing (schema includes briefs table)
└── models/                    # Existing (classification models)

config/
└── vibes/
    └── saas.yaml              # Existing (contains opportunity_brief_sections, evidence_guardrails)

tests/
├── unit/briefs/               # NEW: Unit tests for briefs package
│   ├── test_engine.py
│   ├── test_repository.py
│   ├── test_validation.py
│   └── test_prompting.py
└── test_briefs_page.py        # NEW: Streamlit page tests
```

**Structure Decision**: Option 1 (Single project) — ProductSignal is a monolithic Streamlit app with modular internal packages. New `briefs/` package follows existing pattern (`classification/`, `clustering/`, `scoring/`). Factory function in `__init__.py` follows existing pattern. Streamlit page added under `app/pages/`.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

No constitution violations - all checks pass. No complexity tracking needed.

---

## Phase 0: Research

### Research Tasks

1. **LLM Prompt Engineering for Structured Brief Generation**
   - Task: Research best practices for prompting LLMs to produce structured output with 10 distinct sections
   - Task: Research citation/evidence reference formatting in LLM outputs
   - Task: Research few-shot vs zero-shot for consistent section formatting

2. **Evidence Traceability & Validation Patterns**
   - Task: Research patterns for linking LLM claims to source documents (RAG-style citations)
   - Task: Research validation pipelines for LLM output quality (JSON schema, structured output)
   - Task: Research guardrail enforcement for LLM outputs (max claims without evidence)

3. **LLM Provider Integration for Structured Output**
   - Task: Research Gemini/Anthropic/OpenAI SDK capabilities for structured output (JSON mode, response_schema)
   - Task: Research temperature settings for deterministic narrative generation
   - Task: Research retry/fallback patterns across multi-provider LLM calls

4. **Streamlit UI Patterns for Document Review/Editing**
   - Task: Research Streamlit patterns for document editing with version history
   - Task: Research Streamlit components for evidence traceability UI (clickable references)
   - Task: Research export patterns (Markdown/PDF/HTML) in Streamlit

5. **Database Patterns for Versioned Documents**
   - Task: Research SQLite patterns for document versioning (JSON storage, audit trails)
   - Task: Research foreign key relationships for brief→opportunity→cluster traceability

### Research Output

All research findings will be consolidated in `research.md` with:
- **Decision**: What was chosen
- **Rationale**: Why chosen
- **Alternatives considered**: What else evaluated

---

## Phase 1: Design & Contracts

### Data Model (`data-model.md`)

Entities to define:

1. **OpportunityBrief** - Core brief entity
   - Fields: brief_id, opportunity_id, cluster_id, product_id, status, sections (JSON), evidence_references (JSON), generated_at, updated_at, version
   - Status enum: draft, reviewed, approved, archived
   - Version history: JSON array of {timestamp, user, changes}

2. **BriefSection** - Individual section within brief
   - Fields: section_name, content, evidence_refs (list of feedback_ids), is_fact (bool), assumptions (list)

3. **EvidenceReference** - Link from claim to feedback
   - Fields: feedback_id, quote, supports (category|severity|sentiment|product_area|customer_intent), relevance_score

4. **BriefGenerationRequest** - Input to generation engine
   - Fields: opportunity_id, temperature, max_tokens, include_evidence

5. **ValidationResult** - Output of validation pipeline
   - Fields: is_valid, unsupported_claims (list), missing_sections (list), evidence_coverage (%)

### Contracts (`contracts/`)

Since this is an internal Streamlit application with no external API, contracts focus on:

1. **Internal Service Contracts** (Python interfaces):
   - `BriefEngine.generate(brief_request) -> OpportunityBrief`
   - `BriefRepository.create/get/update/delete`
   - `BriefService.generate_and_store/approve/archive`
   - `ValidationPipeline.validate(brief) -> ValidationResult`
   - `BriefExporter.export(brief, format) -> bytes`

2. **Streamlit Page Contract** (UI state):
   - Session state keys for brief generation workflow
   - Callbacks for generate/review/approve/archive actions

3. **Configuration Contract** (from saas.yaml):
   - `opportunity_brief_sections`: list of 10 section definitions
   - `evidence_guardrails`: require_evidence_references, max_claims_without_evidence, distinguish_facts_from_assumptions

### Quickstart Guide (`quickstart.md`)

Validation scenarios for end-to-end testing:

1. **Prerequisites**: 
   - Run database migrations (if any)
   - Set environment variables (LLM_PROVIDER, API keys)
   - Have scored opportunity with cluster evidence

2. **Generate Brief**:
   - Navigate to Opportunity Briefs page
   - Select scored opportunity
   - Click "Generate Brief"
   - Verify all 10 sections populated with evidence references

3. **Review & Approve**:
   - Edit a section (e.g., "Recommended Investigation")
   - Click "Review" → status changes to "reviewed"
   - Click "Approve" → status changes to "approved", timestamp recorded
   - Click "Archive" → status "archived", hidden from active list

4. **Evidence Traceability**:
   - Click evidence reference in brief
   - Verify original feedback text, source, date displayed
   - Verify verbatim quote matches source

5. **Export** (P1):
   - Export approved brief as Markdown
   - Export as PDF
   - Export as HTML

3. **Edge Cases**:
   - Generate brief for opportunity with no cluster → clear error
   - Generate brief with conflicting feedback → mixed sentiment reflected
   - LLM unavailable → clear error, retry option, draft preserved

---

## Phase 2: Implementation Tasks (for `/speckit.tasks`)

High-level task breakdown (to be expanded by `/speckit.tasks`):

1. **Data Models** (`src/productsignal/briefs/models.py`)
2. **Prompting** (`src/productsignal/briefs/prompting.py`)
3. **Generation Engine** (`src/productsignal/briefs/engine.py`)
4. **Validation Pipeline** (`src/productsignal/briefs/validation.py`)
5. **Repository** (`src/productsignal/briefs/repository.py`)
6. **Service Layer** (`src/productsignal/briefs/service.py`)
7. **Export Module** (`src/productsignal/briefs/export.py`) - P1
8. **Streamlit Page** (`src/productsignal/app/pages/4_Opportunity_Briefs.py`)
9. **Unit Tests** (`tests/unit/briefs/`)
10. **Integration Tests** (`tests/test_briefs_page.py`)

---

## Re-evaluation Gates

- **Post-Phase 0**: Research.md complete, all NEEDS CLARIFICATION resolved
- **Post-Phase 1**: data-model.md, contracts/, quickstart.md complete, Constitution Check re-verified
- **Post-Phase 2**: tasks.md generated, all tasks traceable to spec requirements
- **Implementation**: All tests pass, Constitution Check passes, feature integrated