# Feature Specification: Experiment Hypothesis Generator

**Feature Branch**: `009-experiment-hypothesis`

**Created**: 2026-11-30

**Status**: Draft

**Input**: User description: "Start with P1 Features(Enhancements)- Experiment Hypothesis Generation Follow the requirements from the ProductSignal_PRD_V2.md."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Generate Experiment Hypothesis from Approved Opportunity (Priority: P1)

Product managers need to convert an approved opportunity brief into a testable experiment hypothesis so they can validate product improvements before committing engineering resources.

**Why this priority**: This is the primary value delivery mechanism for the Experiment Hypothesis Generator - transforming validated opportunities into actionable, testable hypotheses that drive product experimentation.

**Independent Test**: Can be fully tested by providing an approved opportunity brief with evidence and verifying the generated hypothesis contains all required components (problem, hypothesis, suggested experiment with target segment, primary/secondary metrics, test approach, guardrails).

**Acceptance Scenarios**:

1. **Given** an approved opportunity brief with evidence, **When** user requests hypothesis generation, **Then** system produces a hypothesis with problem statement, hypothesis statement, and suggested experiment
2. **Given** an opportunity brief without sufficient evidence, **When** hypothesis is generated, **Then** system clearly marks assumptions and highlights missing evidence
3. **Given** a generated hypothesis, **When** user reviews it, **Then** every claim in problem statement and hypothesis is traceable to evidence in the opportunity brief

---

### User Story 2 - Edit and Refine Hypothesis (Priority: P2)

Product managers need to review, edit, and refine generated hypotheses before committing to experiments, ensuring accuracy and alignment with business context.

**Why this priority**: Human-in-the-loop review ensures AI-generated hypotheses are accurate and business-relevant before they drive experimentation decisions. Refined hypotheses become the basis for experiment design.

**Independent Test**: Can be fully tested by generating a hypothesis, editing components, and verifying changes are saved with version history.

**Acceptance Scenarios**:

1. **Given** a generated hypothesis, **When** user edits the hypothesis statement, **Then** changes are saved and version history is maintained
2. **Given** a hypothesis with suggested metrics, **When** user modifies the primary metric, **Then** changes are saved and clearly marked as user-defined vs AI-suggested
3. **Given** a refined hypothesis, **When** user approves it, **Then** status changes to "approved" and timestamp/user is recorded

---

### User Story 3 - Distinguish Suggested vs Actual Metrics (Priority: P1)

Stakeholders need to clearly distinguish between AI-suggested metrics (hypotheses) and actual measured results from experiments, ensuring trust in the experimentation process.

**Why this priority**: The PRD explicitly requires the system to distinguish suggested metrics from actual measured results. Without this distinction, teams may confuse hypotheses with validated results.

**Independent Test**: Can be fully tested by generating a hypothesis and verifying all AI-suggested metrics are clearly labeled as "suggested" vs "actual" with no ambiguity.

**Acceptance Scenarios**:

1. **Given** a hypothesis with suggested metrics, **When** user views the hypothesis, **Then** all AI-suggested metrics are clearly labeled as "suggested"
2. **Given** an experiment with actual results, **When** user records actual results, **Then** actual metrics are clearly labeled as "actual" and visually distinct from suggested
3. **Given** a hypothesis with both suggested and actual metrics, **When** user compares them, **Then** the distinction is visually clear and unambiguous

---

### Edge Cases

- What happens when the opportunity brief has insufficient evidence? → Hypothesis generation should fail with clear error, not produce empty hypothesis
- How does system handle conflicting evidence in the brief? → Hypothesis should reflect mixed evidence and cite both perspectives
- What if the LLM generates a hypothesis not supported by evidence? → System must flag it during validation and require human review
- What if the opportunity brief is missing key sections? → Hypothesis generation should fail with clear error indicating missing sections
- What happens if the LLM service is unavailable? → Return clear error, allow retry, preserve draft state
- What if the hypothesis suggests unmeasurable metrics? → System should flag unmeasurable metrics and suggest alternatives

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST generate a testable experiment hypothesis from an approved opportunity brief and its associated evidence
- **FR-002**: Generated hypothesis MUST contain all required components: problem statement, hypothesis statement, suggested experiment (target segment, primary metric, secondary metrics, test approach, guardrails)
- **FR-003**: System MUST include evidence references (feedback IDs) for every factual claim in problem statement and hypothesis statement
- **FR-004**: System MUST distinguish between facts (backed by evidence) and assumptions (explicitly labeled) in the hypothesis
- **FR-005**: System MUST flag unsupported claims (claims without evidence references) for human review
- **FR-006**: System MUST preserve original evidence verbatim in references (no paraphrasing in evidence links)
- **FR-007**: System MUST clearly label all AI-suggested metrics as "suggested" and distinguish them from actual measured results
- **FR-008**: System MUST support hypothesis status workflow: draft → reviewed → approved → archived
- **FR-009**: System MUST allow human editing of any hypothesis component after generation
- **FR-010**: System MUST maintain version history of hypothesis edits with timestamps
- **FR-011**: System MUST link hypothesis to source opportunity brief and opportunity for traceability
- **FR-012**: System MUST use the active Product Vibe's experiment hypothesis template for structure
- **FR-013**: System MUST use multi-LLM provider infrastructure (Gemini, Anthropic, OpenAI) for hypothesis generation
- **FR-014**: System MUST store generated hypotheses in the `experiments` database table with all components as JSON/TEXT fields
- **FR-015**: System MUST store evidence references as JSON array of feedback IDs in the `experiments.evidence_references` field
- **FR-016**: System MUST reject hypothesis generation if the opportunity brief is not approved or has insufficient evidence
- **FR-017**: System MUST support configurable generation temperature (default 0.1 for deterministic output)
- **FR-018**: System MUST enforce `evidence_guardrails.require_evidence_references: true` - hypotheses without evidence references cannot be approved
- **FR-019**: System MUST enforce `evidence_guardrails.max_claims_without_evidence: 0` - zero tolerance for unsupported claims
- **FR-020**: System MUST provide a UI for generating, reviewing, editing, and approving hypotheses
- **FR-021**: System MUST support exporting hypotheses as Markdown, PDF, and HTML
- **FR-022**: System MUST notify the Product Manager (active product owner) when hypothesis status changes
- **FR-023**: System MUST support recording actual experiment results and linking them to the original hypothesis
- **FR-024**: System MUST distinguish suggested metrics from actual measured results in all views and exports

*Example of marking unclear requirements:*

- **FR-025**: System MUST support exporting hypotheses as Markdown, PDF, and HTML
- **FR-026**: System MUST notify the Product Manager (active product owner) when hypothesis status changes

### Key Entities

- **Experiment Hypothesis**: A structured document generated from an approved opportunity brief containing problem statement, hypothesis statement, suggested experiment (target segment, primary metric, secondary metrics, test approach, guardrails), evidence references, status, and metadata. Linked to one Opportunity Brief and one Opportunity.
- **Opportunity Brief**: An approved evidence-backed product opportunity brief containing 10 analytical sections. Source of problem statement and evidence for hypothesis generation.
- **Opportunity**: A scored product opportunity (from scoring engine) linked to a Cluster. Source of opportunity_id and cluster_id for hypothesis generation.
- **Evidence Reference**: A link from a hypothesis claim to specific feedback record(s) with verbatim quote, supporting aspect, and relevance score.
- **Actual Results**: Recorded experiment outcomes with actual measured metrics, linked to the original hypothesis for comparison with suggested metrics.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Hypothesis generation completes in under 30 seconds for opportunities with up to 50 feedback items in cluster
- **SC-002**: 100% of factual claims in problem statement and hypothesis have at least one evidence reference
- **SC-003**: Zero unsupported claims in approved hypotheses (enforced by validation)
- **SC-005**: Human review time per hypothesis is under 5 minutes (editing + approval)
- **SC-006**: Evidence traceability: clicking any evidence reference displays original feedback in under 2 seconds
- **SC-007**: 100% of AI-suggested metrics clearly labeled as "suggested" vs actual measured results labeled as "actual"

---

## Assumptions

- Active Product Vibe (`saas.yaml`) provides the experiment hypothesis template structure
- Opportunity Brief Generator (Feature 6) is complete and produces approved briefs with evidence
- Opportunity Scoring engine (Feature 5) is complete and produces scored opportunities
- Problem Clustering (Feature 4) is complete and provides clusters with classified feedback
- Multi-LLM provider infrastructure (Gemini, Anthropic, OpenAI) is available via `create_provider()` factory
- User has configured at least one LLM provider API key in environment
- Hypothesis generation uses the same LLM provider configured for classification (consistent model behavior)
- Single-user local MVP - no authentication/authorization needed
- SQLite database is used for storage (experiments table already exists in schema)
- Streamlit UI framework for the hypothesis generation/review page
- Report export (PDF/Markdown/HTML) is P1 scope, not required for MVP
- Notification system for status changes is P1 scope, not required for MVP

---

## Clarifications

### Session 2026-11-30

- Q: What export formats should the system support for hypothesis exports? → A: Markdown, PDF, and HTML
- Q: Who should be notified when hypothesis status changes? → A: Product Manager (active product owner)

---
## Constitution Compliance Checklist

- [ ] **Principle I (Fixed Tech Stack)**: Uses Streamlit, Python 3.12+, SQLite, Multi-LLM Provider, Sentence Transformers, FAISS
- [ ] **Principle II (Deterministic Scoring)**: N/A - Hypothesis generation uses LLM for narrative, not scoring
- [ ] **Principle III (Extend Don't Rewrite)**: Creates new `src/productsignal/experiments/` package, adds Streamlit page, uses existing `experiments` table
- [ ] **Principle IV (PRD Source of Truth)**: Maps to PRD Feature 7 (lines 545-569), uses saas.yaml experiment template
- [ ] **Principle V (P0-First)**: Experiment Hypothesis is P1 Feature 7, depends on completed Brief Generation (Feature 6) and Scoring (Feature 5)
- [ ] **Principle VI (Multi-LLM Provider)**: Uses existing provider factory, configurable via environment
- [ ] **Evidence Traceability**: Every claim links to feedback records (FR-003, FR-004, FR-018, FR-019)
- [ ] **Configuration over Code**: Experiment template from saas.yaml, guardrails from saas.yaml
- [ ] **Test-First**: Unit tests for hypothesis generation, validation, repository before implementation