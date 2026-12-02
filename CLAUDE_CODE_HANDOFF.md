# ProductSignal - Claude Code Handoff Document

> **Project:** ProductSignal - AI-Powered Customer Feedback Intelligence Platform  
> **Status:** MVP ~90% Complete | Core Backend Complete | UI/Export Pending  
> **Date:** 2026-12-02  
> **Transition:** OpenCode → Claude Code

---

## 🎯 Executive Summary

ProductSignal is an AI-powered customer feedback intelligence platform that transforms unstructured customer feedback into structured product insights and actionable product decisions. The core workflow is:

**Customer Feedback → Problem Discovery → Evidence → Prioritization → Opportunity Brief → Experiment Hypothesis → PRD**

### Current Status: **MVP ~90% Complete**
- ✅ **Core Foundation Complete**: Product Context, CSV Ingestion, AI Classification, Problem Clustering, Opportunity Scoring
- ✅ **Experiment Hypothesis Generator (Feature 7)**: **Core Backend Complete** - All models, engine, validation, repository, service, prompting implemented
- 🔄 **In Progress**: Streamlit UI for Experiment Hypothesis Generator, Export module (Markdown/PDF/HTML)
- ⏳ **Pending**: Opportunity Brief Generator (Feature 6), PRD Generator (Feature 8), Report Export (Feature 12)

---

## 📊 Implementation Status Dashboard

| Feature | PRD Spec | Status | Implementation |
|---------|----------|--------|----------------|
| 1. Product Context Setup | Feature 1 | ✅ **DONE** | `Home.py`, `product_context/repository.py` |
| 2. SaaS Product Vibe | Feature 9 | ✅ **DONE** | `config/vibes/saas.yaml`, `config.py` |
| 3. CSV Ingestion | Feature 2 | ✅ **DONE** | `ingestion/csv_ingestion.py`, `pages/2_Feedback_Ingestion.py` |
| 4. Data Validation & Preview | Feature 2 | ✅ **DONE** | `csv_ingestion.py::generate_preview()` |
| 5. AI Feedback Classification | Feature 3 | ✅ **DONE** | Multi-LLM (Gemini/Anthropic/OpenAI/Fake) |
| 6. Problem Clustering | Feature 4 | ✅ **DONE** | FAISS + Threshold Graph Clustering |
| 7. Evidence Explorer | Feature 4 | ✅ **DONE** | Cluster detail view with evidence |
| 8. Opportunity Scoring | Feature 5 | ✅ **DONE** | Deterministic 5-dimension scoring |
| **9. Opportunity Brief** | **Feature 6** | 🔄 **DESIGN COMPLETE** | `specs/008-brief-generation/` - **Ready to implement** |
| **10. Experiment Hypothesis** | **Feature 7** | 🔄 **CORE BACKEND DONE** | `src/productsignal/experiments/` - **UI/Export pending** |
| 11. PRD Generator | Feature 8 | ⏳ NOT STARTED | `specs/` - pending |
| 12. Report Export | Feature 12 | ⏳ NOT STARTED | `experiments/export.py` - stub only |

---

## 🏗️ Architecture Overview

```
ProductSignal (Monolithic Streamlit App)
├── app/
│   ├── Home.py                          # Product context + dashboard
│   └── pages/
│       ├── 2_Feedback_Ingestion.py      # CSV upload/preview/import
│       ├── 3_AI_Classification.py       # Batched classification with recommendations
│       ├── 3_Problem_Clustering.py      # Clustering UI with merge/split/move
│       └── 5_Experiment_Hypothesis.py   # 🆕 Experiment hypothesis generation/review
├── classification/                      # Feature 5: AI Classification
├── clustering/                          # Feature 4: Problem Clustering
├── experiments/                         # 🆕 Feature 7: Experiment Hypothesis
│   ├── __init__.py
│   ├── models.py                        # Pydantic models (Experiment, EvidenceReference, etc.)
│   ├── engine.py                        # Generation engine with structured LLM output
│   ├── validation.py                    # Validation pipeline with evidence traceability
│   ├── repository.py                    # SQLite repo with CRUD, version history
│   ├── service.py                       # Orchestration service
│   ├── prompting.py                     # Structured prompt construction
│   └── export.py                        # Export to Markdown/PDF/HTML (P1)
├── scoring/                             # Feature 5: Opportunity Scoring
├── llm/                                 # Multi-LLM Provider Infrastructure
│   ├── base.py                          # LLMProvider protocol + errors
│   ├── gemini.py                        # Google Generative AI provider
│   ├── anthropic.py                     # Anthropic Messages API provider
│   ├── openai.py                        # OpenAI Chat Completions provider
│   └── fake.py                          # Deterministic test provider
├── db/                                  # SQLite + Migrations
├── config.py                            # ProductVibe, ProviderConfig, loaders
└── config/vibes/saas.yaml              # Complete SaaS vibe configuration
```

---

## 🔑 Key Technical Decisions

### 1. Multi-LLM Provider Architecture
- **Providers**: Google Gemini, Anthropic Claude, OpenAI GPT, Fake (test)
- **Factory Pattern**: `create_provider(config)` with env-based selection
- **Priority**: Explicit `LLM_PROVIDER` > First available API key (Gemini > Anthropic > OpenAI)
- **Structured Output**: Provider-specific (OpenAI JSON schema, Anthropic tool use, Gemini response_mime_type)

### 2. Deterministic Scoring (Constitutional Requirement)
- **Formula**: `Weighted Score = Σ(dimension_score × weight)`, `Opportunity Score = Weighted Score × 20`
- **Dimensions**: Frequency 25%, Severity 25%, Segment Impact 20%, Recency 10%, Business Relevance 20%
- **Implementation**: Pure Python logic in `scoring/engine.py` - no LLM involvement

### 3. Evidence Traceability (Constitutional Requirement)
- Every factual claim must have inline citation: `[FEEDBACK_ID: "verbatim quote"]`
- Validation pipeline enforces: `require_evidence_references=true`, `max_claims_without_evidence=0`
- Zero tolerance for unsupported claims (`max_claims_without_evidence: 0`)

### 4. Configuration over Code
- All weights, thresholds, templates in `config/vibes/saas.yaml`
- Environment variable interpolation: `${VAR}` syntax
- Provider config via `.env` / `.env.example`

### 5. Test-First for New Modules
- New packages require unit tests before implementation
- Fake providers for deterministic testing
- 516 tests passing (all green)

---

## 📋 Implementation Roadmap

### 🎯 Immediate Priority (Next 1-2 weeks)

#### 1. Complete Experiment Hypothesis Generator (Feature 7) - **PRIORITY**
**File**: `specs/009-experiment-hypothesis/tasks.md` (106 tasks, 9 phases)

**Remaining Phases:**
| Phase | Tasks | Description |
|-------|-------|-------------|
| **Phase 6** | 17 tasks | Streamlit UI page (generation, review, evidence panel, workflow) |
| **Phase 7** | 4 tasks | Export module (Markdown/PDF/HTML) |
| **Phase 8** | 5 tasks | Edge case handling & error recovery |
| **Phase 8** | 9 tasks | Unit tests (models, prompting, engine, validation, repo, service, export) |
| **Phase 9** | 3 tasks | Integration tests (generation flow, evidence traceability, page) |
| **Phase 9** | 7 tasks | Polish, quickstart validation, performance, security, test suite |

**Estimated Effort**: ~40-50 hours

#### 2. Implement Opportunity Brief Generator (Feature 6)
**File**: `specs/008-brief-generation/tasks.md` (105 tasks, 10 phases)
- Depends on: Experiment Hypothesis Generator (for evidence reuse)
- Can be parallelized after Feature 7 core backend

### 📋 Medium Priority (Next 2-4 weeks)

| Feature | Spec | Effort | Dependencies |
|---------|------|--------|--------------|
| **Feature 8: PRD Generator** | `specs/` (pending) | ~40 hrs | Feature 6, 7 |
| **Feature 12: Report Export** | `specs/` (pending) | ~20 hrs | Feature 7 export module |
| **Evaluation Dataset** | PRD §10.3 | ~20 hrs | Manual labeling effort |

---

## 🛠️ Development Environment Setup

### Prerequisites
```bash
# Python 3.12+
python --version  # 3.12+

# Dependencies
pip install -r requirements.txt
# Key deps: streamlit, pydantic, google-generativeai, anthropic, openai, 
#           sentence-transformers, faiss-cpu, pytest, pyyaml, reportlab/weasyprint
```

### Environment Configuration
```bash
# Copy and configure
cp .env.example .env

# Required: At least one LLM provider
LLM_PROVIDER=gemini          # or anthropic, openai
GEMINI_API_KEY=your_key_here
ANTHROPIC_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here

# Optional overrides
LLM_MODEL=gemini-3.5-flash-lite
LLM_TEMPERATURE=0.1
LLM_TIMEOUT_SECONDS=30
```

### Running the Application
```bash
# Initialize database
python -c "from productsignal.db.connection import initialize_database; initialize_database()"

# Run Streamlit app
streamlit run src/productsignal/app/Home.py

# Run tests
pytest tests/ -x -q                    # All tests (516 tests)
pytest tests/unit/experiments/ -v      # Experiment unit tests
pytest tests/test_experiments_page.py -v  # Integration tests
```

---

## 🔧 Implementation Patterns to Follow

### Adding New Models
```python
# src/productsignal/experiments/models.py
class NewModel(BaseModel):
    field: str = Field(description="...")
    
    @field_validator("field")
    @classmethod
    def validate_field(cls, v: str) -> str:
        # Validation logic
        return v
```

### Adding LLM Provider
1. Implement `LLMProvider` protocol in `llm/new_provider.py`
2. Register in `llm/__init__.py` factory
2. Add to `ProviderConfig` defaults in `config.py`

### Database Migrations
```python
# In connection.py - add to _migrate_* functions
_EXPERIMENT_MIGRATION_COLUMNS = [
    ("new_column", "ALTER TABLE experiments ADD COLUMN new_column TEXT"),
]
```

---

## 🧪 Testing Strategy

### Test Organization
```
tests/
├── unit/
│   ├── experiments/
│   │   ├── test_models.py       # Pydantic validation
│   │   ├── test_prompting.py    # Prompt construction
│   │   ├── test_engine.py       # Generation engine
│   │   ├── test_validation.py   # Guardrails, citations
│   │   ├── test_repository.py   # CRUD, status transitions
│   │   ├── test_service.py      # Service orchestration
│   │   ├── test_export.py       # Markdown/PDF/HTML export
│   │   └── test_prompting.py    # Prompt construction
│   └── ...
├── integration/
│   ├── test_hypothesis_generation.py
│   ├── test_evidence_traceability.py
│   └── test_experiments_page.py  # Streamlit page tests
└── test_experiments_page.py
```

### Running Tests
```bash
# All tests (516 tests)
pytest tests/ -x -q

# Experiment unit tests only
pytest tests/unit/experiments/ -v

# Integration tests
pytest tests/integration/test_hypothesis_generation.py -v

# Streamlit page tests
pytest tests/test_experiments_page.py -v
```

---

## 📁 Key Files Reference

| File | Purpose | Status |
|------|---------|--------|
| `specs/009-experiment-hypothesis/spec.md` | Feature specification | ✅ Complete |
| `specs/009-experiment-hypothesis/plan.md` | Implementation plan | ✅ Complete |
| `specs/009-experiment-hypothesis/research.md` | Technical decisions | ✅ Complete |
| `specs/009-experiment-hypothesis/data-model.md` | 7 entities + validation | ✅ Complete |
| `specs/009-experiment-hypothesis/contracts/experiment_service.py` | 7 service interfaces | ✅ Complete |
| `specs/009-experiment-hypothesis/quickstart.md` | 6 validation scenarios | ✅ Complete |
| `specs/009-experiment-hypothesis/tasks.md` | 106 tasks, 9 phases | ✅ Complete |
| `specs/008-brief-generation/` | Feature 6 specs | ✅ Design Complete |
| `src/productsignal/experiments/models.py` | 7 entities + validation | ✅ Complete |
| `src/productsignal/experiments/engine.py` | Generation engine | ✅ Complete |
| `src/productsignal/experiments/validation.py` | Validation pipeline | ✅ Complete |
| `src/productsignal/experiments/repository.py` | CRUD + versioning | ✅ Complete |
| `src/productsignal/experiments/service.py` | Service orchestration | ✅ Complete |
| `src/productsignal/experiments/prompting.py` | Prompt construction | ✅ Complete |
| `src/productsignal/experiments/export.py` | Export (MD/PDF/HTML) | ⏳ Stub only |
| `src/productsignal/experiments/prompting.py` | Prompt construction | ✅ Complete |
| `src/productsignal/app/pages/5_Experiment_Hypothesis.py` | Streamlit page | ⏳ **TODO** |
| `src/productsignal/db/connection.py` | DB + migrations | ✅ Complete |
| `config/vibes/saas.yaml` | Experiment template + guardrails | ✅ Complete |

---

## 🚨 Known Issues & Gotchas

| Issue | Impact | Workaround/Fix |
|-------|--------|----------------|
| OpenAI 5xx errors | Retries indefinitely | Fixed: immediate `LLMResponseError` raise |
| Gemini model deprecation | `gemini-1.5-pro` deprecated | Use `gemini-3.5-flash-lite` |
| Evidence quote `supports` field | Missing `customer_intent` enum | Added to `EvidenceReference.supports` |
| JSON parsing failures | LLM returns malformed JSON | Added `json.JSONDecodeError` + `pydantic.ValidationError` handling |
| PDF export missing | `export.py` stub only | Need `reportlab` or `weasyprint` |
| Streamlit page not created | `5_Experiment_Hypothesis.py` missing | **Next priority** |

---

## 📝 Constitutional Compliance Checklist

Before any implementation, verify:

- [ ] **Principle I**: Fixed Tech Stack (Streamlit, Python 3.12+, SQLite, Multi-LLM, Sentence Transformers, FAISS)
- [ ] **Principle II**: Deterministic Scoring (no LLM for scoring calculations)
- [ ] **Principle III**: Extend Don't Rewrite (new packages, not rewrites)
- [ ] **Principle IV**: PRD as Source of Truth (trace to PRD lines)
- [ ] **Principle V**: P0-First Development (P0 before P1)
- [ ] **Principle VI**: Multi-LLM Provider (configurable via env)
- [ ] **Evidence Traceability**: Every claim → `[FEEDBACK_ID: "verbatim quote"]`
- [ ] **Configuration over Code**: saas.yaml for all weights/templates
- [ ] **Test-First**: Unit tests before implementation

---

## 🎯 Quick Start Checklist for Claude Code

```
☐ 1. Review specs/009-experiment-hypothesis/ (spec, plan, research, data-model, contracts, quickstart, tasks)
☐ 2. Run tests: pytest tests/ -x -q  (should show 516 passed)
☐ 2. Verify imports: python -c "from productsignal.experiments import Experiment, ExperimentEngine, ExperimentRepository, ExperimentService, ValidationPipeline"
☐ 3. Start Phase 6: Create src/productsignal/app/pages/5_Experiment_Hypothesis.py
☐ 3. Follow tasks.md Phase 6 → 7 → 8 → 9
☐ 4. Run quickstart.md validation scenarios after each phase
☐ 5. Run full test suite: pytest tests/ -x -q
```

---

## 📞 Support & Context

- **Project Root**: `/Users/bsuraj/ProductSignal`
- **Specs Directory**: `specs/009-experiment-hypothesis/`
- **Source Root**: `src/productsignal/`
- **Tests**: `tests/` (516 passing)
- **Config**: `config/vibes/saas.yaml`, `.env`, `.env.example`
- **Database**: `data/productsignal.db` (SQLite WAL mode)

---

**Welcome to the team!** The core backend is solid - now it's time to build the UI and make this usable for product managers. The foundation is strong, the tests pass, and the specifications are detailed. Happy coding! 🚀