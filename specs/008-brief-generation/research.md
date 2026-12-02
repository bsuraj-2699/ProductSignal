# Research Findings: Opportunity Brief Generation

## 1. LLM Prompt Engineering for Structured Brief Generation

### Decision: Use structured prompt with explicit section definitions and citation instructions

**Rationale**: 
- The spec requires 10 specific sections with evidence citations for factual claims
- Structured prompts with explicit formatting instructions yield more consistent output
- Temperature 0.1 ensures deterministic generation

**Key Findings**:
- **Section-by-section prompting**: Include all 10 section definitions from `saas.yaml` in the prompt
- **Citation format**: Use `[FEEDBACK_ID: "verbatim quote"]` inline citations for evidence traceability
- **Fact vs assumption labeling**: Explicitly instruct LLM to label assumptions with `[ASSUMPTION]` prefix
- **Few-shot examples**: Provide 1-2 example briefs in prompt for format consistency
- **Structured output**: Request JSON output with explicit schema for reliable parsing

**Alternatives Considered**:
- Free-form text with regex parsing → Rejected (unreliable parsing)
- Single monolithic prompt → Rejected (too complex, lower quality)
- Section-by-section generation → Rejected (context loss between sections, slower)

### Decision: Use provider-specific structured output modes where available

**Rationale**: 
- OpenAI supports `response_format={"type": "json_object"}` and `response_schema`
- Anthropic supports `tool_use` for structured output
- Gemini supports `response_mime_type="application/json"`

**Implementation**: Use provider-specific structured output for reliable JSON parsing, fallback to prompt-based parsing for FakeProvider.

---

## 2. Evidence Traceability & Validation Patterns

### Decision: Inline citation format with post-generation validation pipeline

**Rationale**: 
- Inline citations `[FEEDBACK_ID: "verbatim quote"]` are human-readable and machine-parseable
- Post-generation validation ensures evidence guardrails are enforced
- Zero-tolerance policy (`max_claims_without_evidence: 0`) requires strict validation

**Validation Pipeline Design**:
1. **Parse LLM output** as JSON with section structure
2. **Extract citations** from each section using regex `[FEEDBACK_ID: "quote"]`
3. **Verify evidence references**:
   - Feedback ID exists in cluster
   - Quote matches verbatim in source feedback
   - Supports field matches one of: category, severity, sentiment, product_area, customer_intent
4. **Check fact vs assumption labels**: Assumptions marked with `[ASSUMPTION]` don't require evidence
5. **Enforce guardrails**:
   - `require_evidence_references: true` → all factual claims must have ≥1 citation
   - `max_claims_without_evidence: 0` → zero tolerance
   - `distinguish_facts_from_assumptions: true` → assumptions must be labeled

**Alternatives Considered**:
- Separate evidence list per section → Rejected (harder to maintain traceability)
- LLM self-validation → Rejected (unreliable, LLM may hallucinate validation)
- Pre-generation evidence packing → Rejected (token limit issues with large clusters)

---

## 3. LLM Provider Integration for Structured Output

### Decision: Use provider-specific structured output with unified interface

**Provider-Specific Approaches**:

| Provider | Structured Output Method | Implementation |
|----------|-------------------------|----------------|
| **OpenAI** | `response_format={"type": "json_schema", "json_schema": {...}}` | Use `client.chat.completions.create()` with `response_format` |
| **Anthropic** | Tool use (`tools` parameter) | Define `generate_brief` tool with JSON schema, force tool use |
| **Gemini** | `generation_config={"response_mime_type": "application/json", "response_schema": {...}}` | Use `model.generate_content()` with config |
| **FakeProvider** | Deterministic JSON | Return pre-defined test brief |

**Unified Interface**: `BriefEngine.generate()` calls provider-specific method, returns parsed `OpportunityBrief` model.

**Temperature**: 0.1 (configurable via `LLM_TEMPERATURE` env, default 0.1)

**Retry Logic**: 3 retries with exponential backoff for rate limits (429), immediate failure for 5xx errors.

---

## 4. Streamlit UI Patterns for Document Review/Editing

### Decision: Multi-step wizard with session state management

**Page Flow**:
1. **Select Opportunity** → List scored opportunities with cluster info
2. **Generate Brief** → Progress bar, status updates, cancel option
3. **Review Brief** → Side-by-side: generated brief + evidence panel
3. **Edit/Annotate** → Click section to edit, auto-save to session state
4. **Approve/Archive** → Status transitions with confirmation

**Evidence Traceability UI**:
- Clickable citation links in brief text → expandable panel with original feedback
- Evidence panel shows: feedback text, source, date, segment, similarity score
- Visual indicator for unsupported claims (red warning icon)

**Version History**:
- Session state tracks edits per section
- "Show History" expands to show diff per section
- Approve action snapshots current version

**Export** (P1):
- Buttons for Markdown/PDF/HTML download
- Uses `briefs/export.py` module

---

## 5. Database Patterns for Versioned Documents

### Decision: JSON storage in existing `briefs` table with audit trail

**Existing Schema** (from schema.sql):
```sql
briefs (
    brief_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    customer_impact TEXT,
    evidence_summary TEXT,
    affected_segments TEXT,  -- JSON
    frequency_and_severity TEXT,
    existing_limitations TEXT,
    potential_opportunities TEXT,
    risks_and_assumptions TEXT,
    recommended_investigation TEXT,
    suggested_next_steps TEXT,
    evidence_references TEXT,  -- JSON array of feedback_ids
    status TEXT DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'archived')),
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
)
```

**Versioning Strategy**:
- Store version history as JSON in new column `version_history` (ALTER TABLE migration)
- Each version: `{timestamp, user, changes: {section: {old, new}}, status}`
- On edit: append to version_history, update `updated_at`
- On approve/archive: snapshot current version

**Foreign Keys**:
- `opportunity_id` → `opportunities.opportunity_id` (CASCADE)
- `product_id` → `products.product_id` (CASCADE)
- `cluster_id` not stored directly (via opportunity → cluster)

**Evidence References**:
- Store as JSON array: `[{"feedback_id": 123, "quote": "...", "supports": "category", "relevance": 0.95}]`
- Enables rich evidence panel without separate table joins

---

## Consolidated Decisions Summary

| Area | Decision | Key Rationale |
|------|----------|---------------|
| **Prompt Format** | Structured JSON with inline citations | Consistent parsing, evidence traceability |
| **Output Format** | Provider-specific structured JSON | Reliable parsing, type safety |
| **Citation Format** | `[FEEDBACK_ID: "verbatim quote"]` inline | Human-readable, machine-parseable |
| **Validation** | Post-generation pipeline with guardrails | Enforce evidence traceability, zero unsupported claims |
| **UI Flow** | Multi-step wizard with session state | Progressive disclosure, clear status |
| **Evidence UI** | Clickable citations → expandable panel | Traceability without leaving brief |
| **Versioning** | JSON history column + snapshot on approve | Audit trail, point-in-time recovery |
| **Database** | JSON in existing `briefs` table + migration | Minimal schema changes, leverages existing FKs |
| **Export** | Separate module (P1) | Separation of concerns |

---

## Remaining Clarifications (Resolved)

All [NEEDS CLARIFICATION] markers from spec have been resolved:
- FR-021: Export formats → **Markdown, PDF, HTML** (all three)
- FR-022: Notification recipient → **Product Manager (active product owner)**

No remaining clarifications needed. Proceeding to Phase 1 Design.