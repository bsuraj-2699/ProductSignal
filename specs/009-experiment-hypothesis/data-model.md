# Data Model: Experiment Hypothesis Generator

## Entities

### 1. Experiment
**Description**: Core experiment entity representing a generated hypothesis linked to an opportunity and opportunity brief.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| experiment_id | INTEGER | Yes (PK) | Auto-increment primary key |
| opportunity_id | INTEGER | Yes (FK) | References `opportunities.opportunity_id` |
| opportunity_brief_id | INTEGER | Yes (FK) | References `opportunity_briefs.brief_id` |
| product_id | INTEGER | Yes (FK) | References `products.product_id` |
| status | TEXT | Yes | Enum: `draft`, `reviewed`, `approved`, `archived` (default: `draft`) |
| problem_statement | TEXT | Yes | Problem statement narrative |
| hypothesis_statement | TEXT | Yes | Hypothesis statement narrative |
| target_segment | TEXT | Yes | Target customer segment for experiment |
| primary_metric | TEXT | Yes | Primary success metric |
| secondary_metrics | TEXT | No | JSON array of secondary metrics |
| test_approach | TEXT | Yes | Test approach description |
| guardrails | TEXT | Yes | Guardrail metrics and thresholds |
| evidence_references | TEXT | Yes | JSON array of `EvidenceReference` objects |
| version_history | TEXT | No | JSON array of `VersionSnapshot` objects |
| generated_at | TIMESTAMP | Yes | Creation timestamp (UTC) |
| updated_at | TIMESTAMP | Yes | Last modification timestamp (UTC) |

**Relationships**:
- `opportunity_id` → `opportunities.opportunity_id` (CASCADE DELETE)
- `opportunity_brief_id` → `opportunity_briefs.brief_id` (CASCADE DELETE)
- `product_id` → `products.product_id` (CASCADE DELETE)

**Validation Rules**:
- `status` must be one of: `draft`, `reviewed`, `approved`, `archived`
- All 7 hypothesis components must be present and non-empty
- `evidence_references` must be valid JSON array
- `version_history` if present must be valid JSON array

**State Transitions**:
```
draft → reviewed → approved → archived
  ↓         ↓          ↓
archived  archived   archived
```
- Any status can transition to `archived`
- `draft` → `reviewed` after human review
- `reviewed` → `approved` after approval
- `approved` → `archived` after archiving

---

### 2. ExperimentComponent
**Description**: Individual component within an experiment hypothesis.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| component_type | TEXT | Yes | Enum: `problem_statement`, `hypothesis_statement`, `target_segment`, `primary_metric`, `secondary_metrics`, `test_approach`, `guardrails` |
| content | TEXT | Yes | Component narrative text (may contain inline citations) |
| evidence_refs | ARRAY | No | List of feedback_ids cited in this component |
| is_fact | BOOLEAN | Yes | `true` = factual claim (requires evidence), `false` = assumption |
| assumptions | ARRAY | No | List of assumption strings (if `is_fact=false`) |
| is_suggested | BOOLEAN | No | `true` = AI-suggested, `false` = user-defined/actual |
| actual_value | TEXT | No | Actual measured value (for recorded results) |

**Validation Rules**:
- If `is_fact=true`, `evidence_refs` must not be empty (enforced by validation pipeline)
- If `is_fact=false`, `assumptions` should be populated
- Citations in `content` must match format `[FEEDBACK_ID: "verbatim quote"]`

---

### 3. EvidenceReference
**Description**: Links a hypothesis claim to specific source feedback with verbatim quote.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| feedback_id | INTEGER | Yes | References `feedback.feedback_id` |
| quote | TEXT | Yes | Verbatim quote from feedback text |
| supports | TEXT | Yes | Enum: `problem_statement`, `hypothesis_statement`, `target_segment`, `primary_metric`, `secondary_metrics`, `test_approach`, `guardrails` |
| relevance_score | REAL | No | 0.0-1.0 confidence in relevance |

**Validation Rules**:
- `feedback_id` must exist in the source cluster
- `quote` must be exact verbatim substring of `feedback.feedback_text`
- `supports` must be one of: `problem_statement`, `hypothesis_statement`, `target_segment`, `primary_metric`, `secondary_metrics`, `test_approach`, `guardrails`
- `relevance_score` if present must be 0.0-1.0

---

### 4. VersionSnapshot
**Description**: Point-in-time snapshot of experiment for audit trail.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| timestamp | TIMESTAMP | Yes | UTC timestamp of snapshot |
| user | TEXT | Yes | User identifier (e.g., "product_manager") |
| changes | OBJECT | Yes | `{section_name: {old: "...", new: "..."}}` or `{status: {old: "...", new: "..."}}` |
| status_snapshot | TEXT | Yes | Experiment status at time of snapshot |

---

### 5. ExperimentGenerationRequest
**Description**: Input parameters for hypothesis generation engine.

**Fields**:
| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| opportunity_id | INTEGER | Yes | - | Scored opportunity to generate hypothesis for |
| opportunity_brief_id | INTEGER | Yes | - | Approved opportunity brief to use as source |
| temperature | REAL | No | 0.1 | Generation temperature (0.0-2.0) |
| max_tokens | INTEGER | No | 8192 | Max output tokens |
| include_evidence | BOOLEAN | No | true | Include evidence references in prompt |

---

### 6. ValidationResult
**Description**: Result of validation pipeline after LLM generation.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| is_valid | BOOLEAN | Yes | Overall validation pass/fail |
| unsupported_claims | ARRAY | Yes | List of `{section, claim, reason}` for claims without evidence |
| missing_components | ARRAY | Yes | List of missing required component names |
| evidence_coverage | REAL | Yes | Percentage of factual claims with evidence (0.0-1.0) |
| fact_assumption_ratio | REAL | Yes | Ratio of facts to assumptions |

**Validation Rules**:
- `is_valid = true` only if `unsupported_claims` empty, `missing_components` empty, `evidence_coverage = 1.0`
- `max_claims_without_evidence = 0` → any unsupported claim fails validation
- `require_evidence_references = true` → all facts must have ≥1 evidence ref

---

### 7. ActualResults (P1)
**Description**: Recorded experiment outcomes with actual measured metrics.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| experiment_id | INTEGER | Yes | References `experiments.experiment_id` |
| actual_metrics | TEXT | Yes | JSON object with actual measured values |
| recorded_at | TIMESTAMP | Yes | Recording timestamp (UTC) |
| recorded_by | TEXT | Yes | User who recorded results |

---

## Database Schema Mapping

### Existing `experiments` Table (from schema.sql)
```sql
CREATE TABLE IF NOT EXISTS experiments (
    experiment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    hypothesis TEXT,
    target_segment TEXT,
    primary_metric TEXT,
    secondary_metrics TEXT,
    test_approach TEXT,
    guardrails TEXT,
    evidence_references TEXT,
    status TEXT DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'archived')),
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);
```

### Required Migration (Add version_history and opportunity_brief_id columns)
```sql
-- Run during initialize_database() migration
ALTER TABLE experiments ADD COLUMN version_history TEXT;
ALTER TABLE experiments ADD COLUMN opportunity_brief_id INTEGER;
ALTER TABLE experiments ADD CONSTRAINT fk_opportunity_brief 
    FOREIGN KEY (opportunity_brief_id) REFERENCES opportunity_briefs(brief_id) ON DELETE CASCADE;
```

**Migration Logic** (in `connection.py`):
```python
def _migrate_add_experiment_columns(cursor):
    try:
        cursor.execute("ALTER TABLE experiments ADD COLUMN version_history TEXT")
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e):
            raise
    try:
        cursor.execute("ALTER TABLE experiments ADD COLUMN opportunity_brief_id INTEGER")
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e):
            raise
    try:
        cursor.execute("""
            ALTER TABLE experiments ADD CONSTRAINT fk_opportunity_brief 
            FOREIGN KEY (opportunity_brief_id) REFERENCES opportunity_briefs(brief_id) ON DELETE CASCADE
        """)
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e) and "constraint" not in str(e).lower():
            raise
```

---

## Pydantic Models (Implementation Reference)

```python
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime
import json

class EvidenceReference(BaseModel):
    feedback_id: int
    quote: str
    supports: Literal["problem_statement", "hypothesis_statement", "target_segment", "primary_metric", "secondary_metrics", "test_approach", "guardrails"]
    relevance_score: Optional[float] = None

class ExperimentComponent(BaseModel):
    component_type: Literal["problem_statement", "hypothesis_statement", "target_segment", "primary_metric", "secondary_metrics", "test_approach", "guardrails"]
    content: str
    evidence_refs: List[int] = Field(default_factory=list)
    is_fact: bool = True
    assumptions: List[str] = Field(default_factory=list)
    is_suggested: Optional[bool] = None
    actual_value: Optional[str] = None

class Experiment(BaseModel):
    experiment_id: Optional[int] = None
    opportunity_id: int
    opportunity_brief_id: int
    product_id: int
    status: Literal["draft", "reviewed", "approved", "archived"] = "draft"
    problem_statement: str
    hypothesis_statement: str
    target_segment: str
    primary_metric: str
    secondary_metrics: List[str] = Field(default_factory=list)
    test_approach: str
    guardrails: str
    evidence_references: List[EvidenceReference] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class ExperimentGenerationRequest(BaseModel):
    opportunity_id: int
    opportunity_brief_id: int
    temperature: float = 0.1
    max_tokens: int = 8192
    include_evidence: bool = True

class ValidationResult(BaseModel):
    is_valid: bool
    unsupported_claims: List[Dict[str, Any]] = Field(default_factory=list)
    missing_components: List[str] = Field(default_factory=list)
    evidence_coverage: float
    fact_assumption_ratio: float
```

---

## Section Definitions (from saas.yaml)

The 7 required components (from `experiment_hypothesis_template` in saas.yaml):
1. `problem_statement` - Clear articulation of the customer problem
2. `hypothesis_statement` - Testable hypothesis statement
3. `target_segment` - Customer segment for experiment
4. `primary_metric` - Primary success metric
5. `secondary_metrics` - Secondary success metrics
6. `test_approach` - Test approach (controlled rollout, A/B test, etc.)
7. `guardrails` - Guardrail metrics and thresholds