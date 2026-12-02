# Service Contracts: Experiment Hypothesis Generator

## Overview
Internal service contracts for the Experiment Hypothesis package. These define the Python interfaces between components.

---

## 1. ExperimentEngine (Generation Engine)

### `generate(request: ExperimentGenerationRequest) -> Experiment`
Generates a hypothesis from an approved opportunity brief and its cluster evidence.

**Input**: `ExperimentGenerationRequest`
- `opportunity_id`: int (required)
- `opportunity_brief_id`: int (required)
- `temperature`: float (default: 0.1)
- `max_tokens`: int (default: 8192)
- `include_evidence`: bool (default: true)

**Output**: `Experiment`
- Fully populated with all 7 hypothesis components
- Evidence references embedded
- Status: `draft`
- Generated timestamp set

**Errors**:
- `OpportunityNotFoundError`: opportunity_id not found
- `OpportunityBriefNotFoundError`: opportunity_brief_id not found
- `NoClassifiedFeedbackError`: cluster has no classified feedback
- `LLMProviderError`: LLM call failed (rate limit, timeout, etc.)
- `ValidationError`: LLM output failed validation (unsupported claims, missing components)

**Behavior**:
1. Load opportunity, opportunity_brief, cluster, and classified feedback
2. Build prompt with 7 component definitions, evidence, scores
3. Call LLM provider with structured output
4. Parse JSON response into Experiment model
5. Run validation pipeline
6. Return validated Experiment (status: draft)

---

## 2. ExperimentRepository (Database Operations)

### `create(experiment: Experiment) -> int`
Creates new experiment record, returns `experiment_id`.

**Input**: `Experiment` (without `experiment_id`)
**Output**: `experiment_id` (int)
**Errors**: `IntegrityError` (FK violation), `DatabaseError`

### `get(experiment_id: int) -> Optional[Experiment]`
Retrieves experiment by ID with full component content and evidence references.

**Output**: `Experiment` or `None` if not found

### `get_by_opportunity(opportunity_id: int) -> List[Experiment]`
Retrieves all experiments for a given opportunity (should be 1 typically).

### `get_by_brief(opportunity_brief_id: int) -> List[Experiment]`
Retrieves all experiments for a given opportunity brief.

### `update(experiment: Experiment) -> bool`
Updates existing experiment (components, status, evidence_references, version_history, updated_at).

**Returns**: `True` if updated, `False` if not found

### `update_status(experiment_id: int, status: str, rationale: Optional[str] = None) -> bool`
Updates experiment status with optional rationale appended to version history.

**Valid statuses**: `draft`, `reviewed`, `approved`, `archived`

**Returns**: `True` if updated, `False` if not found

### `append_version(experiment_id: int, snapshot: VersionSnapshot) -> bool`
Appends version snapshot to experiment's version_history.

### `list_by_product(product_id: int, status: Optional[str] = None) -> List[Experiment]`
Lists experiments for a product, optionally filtered by status.

### `get_evidence_for_experiment(experiment_id: int) -> List[EvidenceReferenceWithFeedback]`
Returns evidence references with feedback text, source, date, segment, similarity.

---

## 3. ExperimentService (Orchestration)

### `generate_and_store(opportunity_id: int, temperature: float = 0.1) -> Experiment`
Generates hypothesis and stores in database.

**Flow**:
1. Call `ExperimentEngine.generate()`
2. Call `ExperimentRepository.create()`
3. Return created `Experiment`

### `get_experiment(experiment_id: int) -> Optional[Experiment]`
Retrieves experiment with full content.

### `update_section(experiment_id: int, component_type: str, new_content: str, user: str) -> bool`
Updates a specific component, appends to version history.

### `approve_experiment(experiment_id: int, user: str) -> bool`
Approves experiment (status: draft → reviewed → approved).
- Validates evidence guardrails pass
- Snapshots current version
- Updates status to `approved`

### `archive_experiment(experiment_id: int, user: str) -> bool`
Archives experiment (status → archived).

### `record_actual_results(experiment_id: int, actual_metrics: Dict[str, Any], user: str) -> bool`
Records actual experiment results, links to original hypothesis.

### `list_experiments(product_id: int, status: Optional[str] = None) -> List[Experiment]`
Lists experiments for product dashboard.

---

## 4. ValidationPipeline

### `validate(experiment: Experiment) -> ValidationResult`
Runs complete validation pipeline on generated hypothesis.

**Checks**:
1. **Completeness**: All 7 required components present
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
- `missing_components`: List of section names
- `evidence_coverage`: float (0.0-1.0)
- `fact_assumption_ratio`: float

---

## 5. ExperimentExporter (P1)

### `export(experiment: Experiment, format: str, include_evidence: bool = true, include_history: bool = false) -> bytes`
Exports experiment to specified format.

**Formats**: `markdown`, `pdf`, `html`

**Output**: Byte content ready for download

---

## 5. Streamlit Page Contract (UI State)

### Session State Keys
```python
st.session_state.experiment_generation = {
    "selected_opportunity_id": int,
    "generating": bool,
    "generation_progress": float,  # 0.0-1.0
    "generation_status": str,      # "idle", "generating", "validating", "complete", "error"
    "generated_experiment": Experiment | None,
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
- `on_record_results()`: Opens modal to record actual results

---

## 6. Configuration Contract (from saas.yaml)

### `experiment_hypothesis_template` (List[str])
```yaml
experiment_hypothesis_template:
  - problem_statement
  - hypothesis_statement
  - target_segment
  - primary_metric
  - secondary_metrics
  - test_approach
  - guardrails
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
class ExperimentError(Exception): pass
class OpportunityNotFoundError(ExperimentError): pass
class OpportunityBriefNotFoundError(ExperimentError): pass
class NoClassifiedFeedbackError(ExperimentError): pass
class ValidationError(ExperimentError): pass
class LLMProviderError(ExperimentError): pass
class DatabaseError(ExperimentError): pass
class ExportError(ExperimentError): pass
```

---

## Version History Format (JSON)

```json
[
  {
    "timestamp": "2026-11-30T10:30:00Z",
    "user": "product_manager",
    "changes": {
      "hypothesis_statement": {
        "old": "If we simplify automation setup, users will complete it more successfully",
        "new": "If we simplify automation setup and add guided config, users will complete it more successfully"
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