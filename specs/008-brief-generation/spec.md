# Feature Specification: Opportunity Brief Generation

**Feature Branch**: `008-brief-generation`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "start working on Opportunity Brief Generation as per the PRD."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Generate Opportunity Brief from Scored Opportunity (Priority: P1)

Product managers need to generate structured opportunity briefs from scored opportunities so they can share actionable insights with stakeholders without manually compiling evidence and analysis.

**Why this priority**: This is the primary value delivery mechanism - transforming scored opportunities into consumable documents that drive product decisions. Without briefs, scored opportunities remain abstract numbers.

**Independent Test**: Can be fully tested by providing a scored opportunity with evidence and verifying the generated brief contains all 10 required sections with proper evidence references.

**Acceptance Scenarios**:

1. **Given** a scored opportunity with cluster evidence, **When** user requests brief generation, **Then** system produces a brief with all 10 sections populated
2. **Given** an opportunity with missing evidence, **When** brief is generated, **Then** missing sections are clearly marked with [NEEDS EVIDENCE] placeholder
3. **Given** a generated brief, **When** user reviews it, **Then** every claim in "Problem Statement" and "Customer Impact" sections has at least one evidence reference linking to source feedback

---

### User Story 2 - Review and Approve Brief Workflow (Priority: P2)

Product managers need to review, edit, and approve generated briefs before they become official documentation, ensuring accuracy and alignment with business context.

**Why this priority**: Human-in-the-loop review ensures AI-generated content is accurate and business-relevant before it drives decisions. Approved briefs become the source of truth for downstream planning.

**Independent Test**: Can be fully tested by generating a brief, editing sections, changing status through workflow (draft → reviewed → approved → archived), and verifying audit trail.

**Acceptance Scenarios**:

1. **Given** a draft brief, **When** user edits the "Recommended Investigation" section, **Then** changes are saved and version history is maintained
2. **Given** a reviewed brief, **When** user clicks "Approve", **Then** status changes to "approved" and timestamp/user is recorded
3. **Given** an approved brief, **When** user archives it, **Then** status becomes "archived" and it no longer appears in active brief listings

---

### User Story 3 - Evidence Traceability in Briefs (Priority: P1)

Stakeholders need to verify that every claim in the brief is backed by actual customer feedback, ensuring trust in AI-generated analysis.

**Why this priority**: Evidence traceability is a core constitutional requirement (Principle V). Without it, briefs are unverifiable assertions.

**Independent Test**: Can be fully tested by generating a brief and verifying every evidence reference links to valid feedback records with verbatim quotes.

**Acceptance Scenarios**:

1. **Given** a brief with evidence references, **When** user clicks a reference in "Evidence Summary", **Then** system displays the original feedback text, source, and date
2. **Given** a brief claiming "customers report slow exports", **When** user verifies the evidence, **Then** at least one linked feedback record contains the phrase "slow export" or equivalent
3. **Given** a brief with unsupported claims, **When** validation runs, **Then** system flags claims without evidence references as "unsupported"

---

### Edge Cases

- What happens when the opportunity has zero classified feedback in its cluster? → Brief generation should fail with clear error, not produce empty brief
- How does system handle clusters with conflicting feedback (some positive, some negative)? → Brief should reflect mixed sentiment and cite both perspectives
- What if the LLM generates a claim not supported by any evidence? → System must flag it during validation and require human review
- How are very long feedback texts handled in evidence references? → Truncate with ellipsis but link to full text
- What happens if the LLM service is unavailable during generation? → Return clear error, allow retry, preserve draft state

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST generate a structured opportunity brief from a scored opportunity and its associated cluster evidence
- **FR-002**: Generated brief MUST contain all 10 required sections: Problem Statement, Customer Impact, Evidence Summary, Affected Segments, Frequency and Severity, Existing Limitations, Potential Opportunities, Risks and Assumptions, Recommended Investigation, Suggested Next Steps
- **FR-003**: System MUST include evidence references (feedback IDs) for every factual claim in Problem Statement, Customer Impact, and Evidence Summary sections
- **FR-004**: System MUST distinguish between facts (backed by evidence) and assumptions (explicitly labeled) in the brief
- **FR-005**: System MUST flag unsupported claims (claims without evidence references) for human review
- **FR-006**: System MUST preserve original feedback verbatim in evidence references (no paraphrasing in evidence links)
- **FR-007**: System MUST support brief status workflow: draft → reviewed → approved → archived
- **FR-008**: System MUST allow human editing of any brief section after generation
- **FR-009**: System MUST maintain version history of brief edits with timestamps
- **FR-010**: System MUST link brief to source opportunity and cluster for traceability
- **FR-011**: System MUST use the active Product Vibe's `opportunity_brief_sections` configuration for section structure
- **FR-012**: System MUST use the active Product Vibe's `evidence_guardrails` configuration for validation rules
- **FR-013**: System MUST use multi-LLM provider infrastructure (Gemini, Anthropic, OpenAI) for brief generation
- **FR-014**: System MUST store generated briefs in the `briefs` database table with all 10 sections as JSON/TEXT fields
- **FR-015**: System MUST store evidence references as JSON array of feedback IDs in the `briefs.evidence_references` field
- **FR-016**: System MUST reject brief generation if the opportunity has no associated cluster or no classified feedback
- **FR-017**: System MUST support configurable generation temperature (default 0.1 for deterministic output)
- **FR-018**: System MUST enforce `evidence_guardrails.require_evidence_references: true` - briefs without evidence references cannot be approved
- **FR-019**: System MUST enforce `evidence_guardrails.max_claims_without_evidence: 0` - zero tolerance for unsupported claims
- **FR-020**: System MUST provide a UI for generating, reviewing, editing, and approving briefs

*Example of marking unclear requirements:*

- **FR-021**: System MUST support exporting briefs as Markdown, PDF, and HTML
- **FR-022**: System MUST notify the Product Manager (active product owner) when brief status changes

### Key Entities

- **Opportunity Brief**: A structured document generated from a scored opportunity containing 10 analytical sections, evidence references, status, and metadata. Linked to one Opportunity and one Cluster.
- **Opportunity**: A scored product opportunity (from scoring engine) linked to a Cluster. Source of cluster_id and product_id for brief generation.
- **Cluster**: A group of similar feedback items. Source of evidence (feedback items) for brief generation.
- **Feedback**: Individual customer feedback records. Source of verbatim evidence quotes and metadata (source, segment, date).
- **Evidence Reference**: A link from a brief claim to specific feedback record(s) with verbatim quote, supporting aspect, and relevance score.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Brief generation completes in under 60 seconds for opportunities with up to 100 feedback items in cluster
- **SC-002**: 100% of factual claims in Problem Statement and Customer Impact sections have at least one evidence reference
- **SC-003**: Zero unsupported claims in approved briefs (enforced by validation)
- **SC-004**: Brief generation succeeds for 95% of scored opportunities with valid cluster evidence
- **SC-005**: Human review time per brief is under 10 minutes (editing + approval)
- **SC-006**: Evidence traceability: clicking any evidence reference displays original feedback in under 2 seconds

---

## Assumptions

- Active Product Vibe (`saas.yaml`) provides the 10 section definitions and evidence guardrails configuration
- Opportunity Scoring engine (Feature 5) is complete and produces scored opportunities with cluster_id
- Problem Clustering (Feature 4) is complete and provides clusters with classified feedback
- Multi-LLM provider infrastructure (Gemini, Anthropic, OpenAI) is available via `create_provider()` factory
- User has configured at least one LLM provider API key in environment
- Brief generation uses the same LLM provider configured for classification (consistent model behavior)
- Single-user local MVP - no authentication/authorization needed
- SQLite database is used for storage (briefs table already exists in schema)
- Streamlit UI framework for the brief generation/review page
- Report export (PDF/Markdown/HTML) is P1 scope (Feature 12), not required for MVP
- Notification system for status changes is P1 scope, not required for MVP

---

## Constitution Compliance Checklist

- [ ] **Principle I (Fixed Tech Stack)**: Uses Streamlit, Python 3.12+, SQLite, Multi-LLM Provider, Sentence Transformers, FAISS
- [ ] **Principle II (Deterministic Scoring)**: N/A - Brief generation uses LLM for narrative, not scoring
- [ ] **Principle III (Extend Don't Rewrite)**: Creates new `src/productsignal/briefs/` package, adds Streamlit page, uses existing `briefs` table
- [ ] **Principle IV (PRD Source of Truth)**: Maps to PRD Feature 6 (lines 516-543), uses saas.yaml brief sections
- [ ] **Principle V (P0-First)**: Brief Generation is P0 Feature 9, depends on completed Scoring (Feature 5) and Clustering (Feature 4)
- [ ] **Principle VI (Multi-LLM Provider)**: Uses existing provider factory, configurable via environment
- [ ] **Evidence Traceability**: Every claim links to feedback records (FR-003, FR-005, FR-016, FR-017)
- [ ] **Configuration over Code**: Section structure from saas.yaml, guardrails from saas.yaml
- [ ] **Test-First**: Unit tests for brief generation, validation, repository before implementation

---

## Notes for Implementation

### LLM Prompt Design
The brief generation prompt should:
1. Include the 10 section definitions from `opportunity_brief_sections` in saas.yaml
2. Provide cluster evidence (feedback texts, categories, sentiments, segments, dates)
3. Include opportunity scores and scoring rationale
4. Instruct LLM to cite evidence references for every claim
5. Explicitly label assumptions vs facts
6. Use temperature 0.1 for consistency

### Validation Pipeline
1. Parse LLM output as structured sections
2. Verify all 10 sections present
3. Check evidence references exist for factual claims
4. Verify evidence references point to valid feedback IDs in the cluster
5. Enforce `max_claims_without_evidence: 0`
6. Flag unsupported claims for human review
7. Only allow approval if validation passes

### Database Operations
- Use existing `briefs` table schema
- Store sections as TEXT (JSON or plain text)
- Store `evidence_references` as JSON array of feedback IDs
- Maintain `status`, `generated_at`, `updated_at` timestamps
- Add foreign keys to `opportunities` and `products` tables