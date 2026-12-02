# Data Model: Opportunity Brief Generation

## Entities

### 1. OpportunityBrief
**Description**: Core brief entity representing a generated opportunity brief linked to a scored opportunity and its cluster.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| brief_id | INTEGER | Yes (PK) | Auto-increment primary key |
| opportunity_id | INTEGER | Yes (FK) | References `opportunities.opportunity_id` |
| cluster_id | INTEGER | Yes (FK) | References `clusters.cluster_id` (via opportunity) |
| product_id | INTEGER | Yes (FK) | References `products.product_id` |
| status | TEXT | Yes | Enum: `draft`, `reviewed`, `approved`, `archived` (default: `draft`) |
| sections | TEXT | Yes | JSON object: `{section_name: SectionContent}` |
| evidence_references | TEXT | Yes | JSON array of `EvidenceReference` objects |
| version_history | TEXT | No | JSON array of `VersionSnapshot` objects |
| generated_at | TIMESTAMP | Yes | Creation timestamp (UTC) |
| updated_at | TIMESTAMP | Yes | Last modification timestamp (UTC) |

**Relationships**:
- `opportunity_id` → `opportunities.opportunity_id` (CASCADE DELETE)
- `product_id` → `products.product_id` (CASCADE DELETE)
- Implicit `cluster_id` via `opportunities.cluster_id` (FK to `clusters`)

**Validation Rules**:
- `status` must be one of: `draft`, `reviewed`, `approved`, `archived`
- `sections` must contain all 10 required section keys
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

### 2. SectionContent
**Description**: Content and metadata for a single brief section.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| content | TEXT | Yes | Section narrative text (may contain inline citations) |
| evidence_refs | ARRAY | No | List of feedback_ids cited in this section |
| is_fact | BOOLEAN | Yes | `true` = factual claim (requires evidence), `false` = assumption |
| assumptions | ARRAY | No | List of assumption strings (if `is_fact=false`) |

**Validation Rules**:
- If `is_fact=true`, `evidence_refs` must not be empty (enforced by validation pipeline)
- If `is_fact=false`, `assumptions` should be populated
- Citations in `content` must match format `[FEEDBACK_ID: "verbatim quote"]`

---

### 3. EvidenceReference
**Description**: Links a brief claim to specific source feedback with verbatim quote.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| feedback_id | INTEGER | Yes | References `feedback.feedback_id` |
| quote | TEXT | Yes | Verbatim quote from feedback text |
| supports | TEXT | Yes | Enum: `category`, `severity`, `sentiment`, `product_area`, `customer_intent` |
| relevance_score | REAL | No | 0.0-1.0 confidence in relevance |

**Validation Rules**:
- `feedback_id` must exist in the source cluster
- `quote` must be exact verbatim substring of `feedback.feedback_text`
- `supports` must be one of: `category`, `severity`, `sentiment`, `product_area`, `customer_intent`
- `relevance_score` if present must be 0.0-1.0

---

### 4. VersionSnapshot
**Description**: Point-in-time snapshot of brief for audit trail.

**Fields**:
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| timestamp | TIMESTAMP | Yes | UTC timestamp of snapshot |
| user | TEXT | Yes | User identifier (e.g., "product_manager") |
| changes | OBJECT | Yes | `{section_name: {old: "...", new: "..."}}` or `{status: {old: "...", new: "..."}}` |
| status_snapshot | TEXT | Yes | Brief status at time of snapshot |

---

### 5. BriefGenerationRequest
**Description**: Input parameters for brief generation engine.

**Fields**:
| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| opportunity_id | INTEGER | Yes | - | Scored opportunity to generate brief for |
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
| missing_sections | ARRAY | Yes | List of missing required section names |
| evidence_coverage | REAL | Yes | Percentage of factual claims with evidence (0.0-1.0) |
| fact_assumption_ratio | REAL | Yes | Ratio of facts to assumptions |

**Validation Rules**:
- `is_valid = true` only if `unsupported_claims` empty, `missing_sections` empty, `evidence_coverage = 1.0`
- `max_claims_without_evidence = 0` → any unsupported claim fails validation
- `require_evidence_references = true` → all facts must have ≥1 evidence ref

---

### 7. BriefExportRequest (P1)
**Description**: Parameters for brief export.

**Fields**:
| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| brief_id | INTEGER | Yes | - | Brief to export |
| format | TEXT | Yes | `markdown` | Enum: `markdown`, `pdf`, `html` |
| include_evidence | BOOLEAN | No | true | Include evidence panel in export |
| include_history | BOOLEAN | No | false | Include version history in export |

---

## Database Schema Mapping

### Existing `briefs` Table (from schema.sql)
```sql
CREATE TABLE IF NOT EXISTS briefs (
    brief_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    customer_impact TEXT,
    evidence_summary TEXT,
    affected_segments TEXT,           -- JSON
    frequency_and_severity TEXT,
    existing_limitations TEXT,
    potential_opportunities TEXT,
    risks_and_assumptions TEXT,
    recommended_investigation TEXT,
    suggested_next_steps TEXT,
    evidence_references TEXT,         -- JSON array
    status TEXT DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'archived')),
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);
```

### Required Migration (Add version_history column)
```sql
-- Run during initialize_database() migration
ALTER TABLE briefs ADD COLUMN version_history TEXT;
```

**Migration Logic** (in `connection.py`):
```python
def _migrate_add_version_history(cursor):
    try:
        cursor.execute("ALTER TABLE briefs ADD COLUMN version_history TEXT")
    except sqlite3.OperationalError as e:
        if "duplicate column name" not in str(e):
            raise
```

---

## Pydantic Models (Implementation Reference)

```python
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime
import json

class SectionContent(BaseModel):
    content: str
    evidence_refs: List[int] = Field(default_factory=list)
    is_fact: bool = True
    assumptions: List[str] = Field(default_factory=list)

class EvidenceReference(BaseModel):
    feedback_id: int
    quote: str
    supports: Literal["category", "severity", "sentiment", "product_area", "customer_intent"]
    relevance_score: Optional[float] = None

class OpportunityBrief(BaseModel):
    brief_id: Optional[int] = None
    opportunity_id: int
    cluster_id: int
    product_id: int
    status: Literal["draft", "reviewed", "approved", "archived"] = "draft"
    sections: Dict[str, SectionContent]
    evidence_references: List[EvidenceReference] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class ValidationResult(BaseModel):
    is_valid: bool
    unsupported_claims: List[Dict[str, Any]] = Field(default_factory=list)
    missing_sections: List[str] = Field(default_factory=list)
    evidence_coverage: float
    fact_assumption_ratio: float
```

---

## Section Definitions (from saas.yaml)

The 10 required sections (from `opportunity_brief_sections` in saas.yaml):
1. `problem_statement` - Clear articulation of the customer problem
2. `customer_impact` - How the problem affects customers
3. `evidence_summary` - Summary of supporting feedback evidence
4. `affected_segments` - Customer segments impacted
5. `frequency_and_severity` - How often and how severe
6. `existing_limitations` - Current product limitations
7. `potential_opportunities` - Product improvement opportunities
8. `risks_and_assumptions` - Risks and explicit assumptions
9. `recommended_investigation` - Recommended next steps for investigation
10. `suggested_next_steps` - Actionable next steps for product team