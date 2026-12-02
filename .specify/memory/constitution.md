<!--
Sync Impact Report
Version change: 3.0.0 → 4.0.0 (MAJOR - stack change)
Modified principles: I. Fixed Technology Stack (LLM Inference changed from single Groq to multi-provider: Gemini, Anthropic, OpenAI with model selection)
Modified sections: Technology Stack Constraints (updated LLM provider to multi-provider with model selection)
Added sections: Multi-LLM Provider Configuration (new section for provider selection and configuration)
Removed sections: Groq-specific configuration (removed Groq-specific model and endpoint)
Follow-up TODOs: None (all multi-LLM provider tasks completed)
-->

# ProductSignal Constitution

## Core Principles

### I. Fixed Technology Stack
The technology stack is fixed and MUST NOT be changed without constitutional amendment:
- **Frontend**: Streamlit
- **Application Logic**: Python 3.12+
- **Database**: SQLite (WAL mode, foreign keys enabled)
- **LLM Inference**: Multi-provider (Gemini, Anthropic, OpenAI) with configurable model selection
- **Embeddings**: Sentence Transformers (local)
- **Vector Search**: FAISS or ChromaDB (to be determined during clustering implementation)

Rationale: Using a multi-provider LLM architecture with configurable model selection provides flexibility to use the best available model for each use case while maintaining cost predictability. Provider selection is configuration-driven via environment variables. Embeddings and vector search remain local for privacy and data sovereignty.

### II. Deterministic Scoring
Opportunity scoring MUST be calculated by deterministic Python logic, never by LLM output.

The scoring formula is defined in the active Product Vibe configuration (saas.yaml):
- Frequency: 25%
- Severity: 25%
- Segment Impact: 20%
- Recency: 10%
- Business Relevance: 20%

Final Score = (Σ dimension_score × weight) × 20, yielding a 20–100 range.
LLMs may recommend dimension scores with explanations, but the application computes the final score. Missing evidence MUST NOT be silently converted into high scores.

Rationale: Reproducibility, explainability, and auditability of prioritization decisions are core product requirements (PRD §11.3, §5.4).

### III. Extend, Don't Rewrite
Existing modules MUST be extended rather than rewritten or re-scaffolded.

New functionality is added by:
- Creating new modules in appropriate packages (e.g., `src/productsignal/clustering/`, `src/productsignal/prioritization/`)
- Adding new database tables via migration (schema.sql + connection.py migration logic)
- Extending existing models with optional fields (Pydantic `Optional` with defaults)
- Adding new Streamlit pages under `src/productsignal/app/pages/`

Rationale: The codebase already implements Product Context, Ingestion, and Classification (P0 foundation). Rewriting introduces regression risk and delays the MVP target.

### IV. PRD as Source of Truth
ProductSignal_PRD_V2.md is the authoritative specification. All implementation decisions MUST trace to PRD requirements.

- Every P0/P1 feature maps to a PRD section (Features 1–9, MVP Scope §16)
- Database schema entities match PRD §12 exactly
- Classification taxonomy matches PRD §3.57 (12 SaaS categories)
- Scoring weights match PRD §5.59 (5 dimensions, specified percentages)
- Analytical questions match PRD §7.1–7.4 verbatim

Deviations from PRD MUST be documented in STATUS.md with rationale.

Rationale: The PRD is the approved product specification. Traceability ensures the MVP delivers the committed scope.

### V. P0-First Development
P0 features (Core MVP) MUST be completed before any P1/P2 work begins.

P0 Features (PRD §16):
1. Product Context Setup ✓
2. SaaS Product Vibe ✓
3. CSV Ingestion ✓
4. Data Validation & Preview ✓
5. AI Feedback Classification ✓
6. Problem Clustering (in progress)
7. Evidence Explorer
8. Opportunity Scoring
9. Opportunity Brief Generation

P1 Features (deferred until P0 complete):
- Experiment Hypothesis Generation
- Editable PRD Generation
- Report Export
- Manual Cluster Correction

Rationale: The roadmap sequences work so each deliverable enables the next. Clustering unblocks Scoring, which unblocks Briefs.

### VI. Multi-LLM Provider Configuration
The application MUST support multiple LLM providers with runtime selection via configuration:

**Supported Providers:**
- **Gemini** (Google): `gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-2.0-flash`
- **Anthropic**: `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-opus-20240229`
- **OpenAI**: `gpt-4o`, `gpt-4o-mini`, `gpt-4-turbo`

**Configuration via Environment Variables (.env / .env.example):**
- `LLM_PROVIDER`: Active provider name (`gemini`, `anthropic`, `openai`)
- `LLM_MODEL`: Model name specific to the provider
- `LLM_BASE_URL`: API base URL (provider-specific defaults)
- `LLM_API_KEY`: API key for the selected provider (e.g., `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`)
- `LLM_TIMEOUT_SECONDS`: Request timeout (default: 30)
- `LLM_TEMPERATURE`: Generation temperature (default: 0.1)

**Provider Selection Logic:**
1. If `LLM_PROVIDER` is set, use that provider
2. If not set but API key for a provider exists, default to that provider (priority: Gemini > Anthropic > OpenAI)
3. If no provider configured, fail fast with clear error message

**Configuration File (config/vibes/saas.yaml):**
```yaml
llm:
  provider: ${LLM_PROVIDER}  # gemini, anthropic, openai
  model: ${LLM_MODEL}
  base_url: ${LLM_BASE_URL}
  timeout_seconds: ${LLM_TIMEOUT_SECONDS}
  temperature: ${LLM_TEMPERATURE}
  api_key_env: ${LLM_API_KEY_ENV}
```

Rationale: Multi-provider support allows users to choose the best LLM for their needs (cost, quality, latency) without code changes. Configuration via environment variables enables seamless switching between providers and models.

## Technology Stack Constraints

The following constraints are non-negotiable for the MVP:

- **LLM Inference**: Multi-provider (Gemini, Anthropic, OpenAI) with configurable model selection; API keys via environment variables
- **Embeddings**: Local Sentence Transformers (no external API)
- **Vector Search**: FAISS or ChromaDB embedded only (no external service)
- **Database**: SQLite only; no PostgreSQL, no managed services
- **No authentication/authorization**: Single-user local MVP
- **No real-time integrations**: CSV import only; API connectors are P2+

These constraints exist to balance model quality with data sovereignty and cost predictability.

## Development Workflow

1. **Spec-Driven**: Use `/speckit.specify` for new features, `/speckit.plan` for implementation plans, `/speckit.tasks` for task breakdown
2. **Test-First for New Modules**: New packages (clustering, prioritization, briefs) require unit tests before implementation
3. **Database Migrations**: Schema changes via `initialize_database()` migration logic in `connection.py`; no manual ALTER TABLE
4. **Configuration over Code**: Scoring weights, taxonomies, prompts live in `config/vibes/*.yaml`; code reads config
5. **Evidence Traceability**: Every AI-generated claim must link to source feedback records (PRD §13.3)

## Governance

This constitution supersedes all other development practices for ProductSignal.

**Amendment Procedure**:
1. Propose changes via `/speckit.constitution` with rationale
2. Document impact on in-flight work and migration needs
3. Version bump follows semantic versioning:
   - MAJOR: Principle removal/redefinition, stack changes
   - MINOR: New principle, material guidance expansion
   - PATCH: Clarifications, typo fixes
4. Ratification requires human approval (no automated merges)

**Compliance Review**:
- All PRs must verify constitution compliance
- Complexity must be justified against P0 scope
- STATUS.md must reflect current implementation state vs PRD
- Use `.specify/memory/constitution.md` for runtime development guidance

**Version**: 4.0.0 | **Ratified**: 2026-11-26 | **Last Amended**: 2026-11-29