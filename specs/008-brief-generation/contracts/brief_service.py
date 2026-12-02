# Service Contracts: Opportunity Brief Generation

## Overview
Internal service contracts for the Brief Generation package. These define the Python interfaces between components.

---

## 1. BriefEngine (Generation Engine)

### `generate_brief(request: BriefGenerationRequest) -> OpportunityBrief`
Generates a brief from a scored opportunity and its cluster evidence.

**Input**: `BriefGenerationRequest`
- `opportunity_id`: int (required)
- `temperature`: float (default: 0.1)
- `max_tokens`: int (default: 8192)
- `include_evidence`: bool (default: true)

**Output**: `OpportunityBrief`
- Fully populated with all 10 sections
- Evidence references embedded
- Status: `draft`
- Generated timestamp set

**Errors**:
- `OpportunityNotFoundError`: opportunity_id not found
- `ClusterNotFoundError`: opportunity has no associated cluster
- `NoClassifiedFeedbackError`: cluster has no classified feedback
- `LLMProviderError`: LLM call failed (rate limit, timeout, etc.)
- `ValidationError`: LLM output failed validation (unsupported claims, missing sections)

**Behavior**:
1. Load opportunity, cluster, and classified feedback
2. Build prompt with 10 section definitions, evidence, scores
3. Call LLM provider with structured output
4. Parse JSON response into OpportunityBrief
5. Run validation pipeline
6. Return validated OpportunityBrief (status: draft)

---

## 2. BriefRepository (Database Operations)

### `create(brief: OpportunityBrief) -> int`
Creates new brief record, returns `brief_id`.

**Input**: `OpportunityBrief` (without `brief_id`)
**Output**: `brief_id` (int)
**Errors**: `IntegrityError` (FK violation), `DatabaseError`

### `get(brief_id: int) -> Optional[OpportunityBrief]`
Retrieves brief by ID with full section content and evidence references.

**Output**: `OpportunityBrief` or `None` if not found

### `get_by_opportunity(opportunity_id: int) -> List[OpportunityBrief]`
Retrieves all briefs for a given opportunity (should be 1 typically).

### `update(brief: OpportunityBrief) -> bool`
Updates existing brief (sections, status, evidence_references, version_history, updated_at).

**Returns**: `True` if updated, `False` if not found

### `update_status(brief_id: int, status: str, rationale: Optional[str] = None) -> bool`
Updates brief status with optional rationale appended to version history.

**Valid statuses**: `draft`, `reviewed`, `approved`, `archived`

**Returns**: `True` if updated, `False` if not found

### `append_version(brief_id: int, snapshot: VersionSnapshot) -> bool`
Appends version snapshot to brief's version_history.

### `list_by_product(product_id: int, status: Optional[str] = None) -> List[OpportunityBrief]`
Lists briefs for a product, optionally filtered by status.

### `delete(brief_id: int) -> bool`
Deletes brief (soft delete via status=archived preferred).

---

## 3. BriefService (Orchestration)

### `generate_and_store(opportunity_id: int, temperature: float = 0.1) -> OpportunityBrief`
Generates brief and stores in database.

**Flow**:
1. Call `BriefEngine.generate()`
2. Call `BriefRepository.create()`
3. Return created `OpportunityBrief`

### `get_brief(brief_id: int) -> Optional[OpportunityBrief]`
Retrieves brief with full content.

### `update_section(brief_id: int, section_name: str, new_content: str, user: str) -> bool`
Updates a specific section, appends to version history.

### `approve_brief(brief_id: int, user: str) -> bool`
Approves brief (status: draft → reviewed → approved).
- Validates evidence guardrails pass
- Snapshots current version
- Updates status to `approved`

### `archive_brief(brief_id: int, user: str) -> bool`
Archives brief (status → archived).

### `list_briefs(product_id: int, status: Optional[str] = None) -> List[OpportunityBrief]`
Lists briefs for product dashboard.

---

## 4. ValidationPipeline

### `validate(brief: OpportunityBrief) -> ValidationResult`
Runs complete validation pipeline on generated brief.

**Checks**:
1. **Completeness**: All 10 required sections present
2. **Evidence Coverage**: 100% of factual claims have ≥1 evidence reference
3. **Evidence Validity**: All cited feedback_ids exist in cluster, quotes match verbatim
4. **Fact/Assumption**: Facts have evidence, assumptions labeled
5. **Guardrails**: 
   - `require_evidence_references=true` → no unsupported facts
   - `max_claims_without_evidence=0` → zero tolerance
   - `distinguish_facts_from_assumptions=true` → assumptions labeled

**Output**: `ValidationResult`
- `is_valid`: bool
- `unsupported_claims`: List of {section, claim, reason}
- `missing_sections`: List of section names
- `evidence_coverage`: float (0.0-1.0)
- `fact_assumption_ratio`: float

---

## 5. BriefExporter (P1)

### `export(brief: OpportunityBrief, format: str, include_evidence: bool = true, include_history: bool = false) -> bytes`
Exports brief to specified format.

**Formats**: `markdown`, `pdf`, `html`

**Output**: Byte content ready for download

---

## 5. Streamlit Page Contract (UI State)

### Session State Keys
```python
st.session_state.brief_generation = {
    "selected_opportunity_id": int,
    "generating": bool,
    "generation_progress": float,  # 0.0-1.0
    "generation_status": str,      # "idle", "generating", "validating", "complete", "error"
    "generated_brief": OpportunityBrief | None,
    "validation_result": ValidationResult | None,
    "editing_section": str | None,
    "edit_content": str,
    "show_history": bool,
    "error_message": str | None,
}
```

### Callbacks
- `on_generate_click()`: Starts generation, sets `generating=true`
- `on_review_click()`: Sets status to `reviewed`
- `on_approve_click()`: Validates → approves if valid
- `on_archive_click()`: Sets status to `archived`
- `on_section_edit(section)`: Opens editor for section
- `on_save_edit()`: Saves edit, appends to version history
- `on_export_click(format)`: Triggers export download

---

## 6. Configuration Contract (from saas.yaml)

### `opportunity_brief_sections` (List[str])
```yaml
opportunity_brief_sections:
  - problem_statement
  - customer_impact
  - evidence_summary
  - affected_segments
  - frequency_and_severity
  - existing_limitations
  - potential_opportunities
  - risks_and_assumptions
  - recommended_investigation
  - suggested_next_steps
```

### `evidence_guardrails` (Dict)
```yaml
evidence_guardrails:
  require_evidence_references: true
  distinguish_facts_from_assumptions: true
  flag_unsupported_claims: true
  preserve_original_feedback: true
  max_claims_without_evidence: 0
```

---

## 7. LLM Provider Contract

### `create_provider(config: ProviderConfig) -> LLMProvider`
Factory function returning provider instance.

### Provider Interface
```python
class LLMProvider(Protocol):
    def generate(prompt: str, system_prompt: str, temperature: float, timeout: float) -> LLMResponse
    def health_check(timeout: float) -> bool
```

### LLMResponse
```python
class LLMResponse:
    text: str                    # Raw generated text
    provider: str                # Provider name
    model: str                   # Model name
    duration_seconds: float
    metadata: Dict[str, Any]     # Token usage, etc.
```

---

## Error Types

```python
class BriefGenerationError(Exception): pass
class OpportunityNotFoundError(BriefGenerationError): pass
class ClusterNotFoundError(BriefGenerationError): pass
class NoClassifiedFeedbackError(BriefGenerationError): pass
class ValidationError(BriefGenerationError): pass
class LLMProviderError(BriefGenerationError): pass
class DatabaseError(BriefGenerationError): pass
class ExportError(BriefGenerationError): pass
```

---

## Version History Format (JSON)

```json
[
  {
    "timestamp": "2026-11-30T10:30:00Z",
    "user": "product_manager",
    "changes": {
      "recommended_investigation": {
        "old": "Investigate export crashes",
        "new": "Investigate export crashes and add retry logic"
      }
    },
    "status_snapshot": "draft"
  },
  {
    "timestamp": "2026-11-30T11:00:00Z",
    "user": "product_manager",
    "changes": {
      "status": {"old": "draft", "new": "reviewed"}
    },
    "status_snapshot": "reviewed"
  }
]
```