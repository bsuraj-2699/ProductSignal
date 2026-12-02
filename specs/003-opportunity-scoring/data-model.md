# Data Model: Opportunity Scoring

**Feature**: Opportunity Scoring (specs/003-opportunity-scoring/)
**Date**: 2026-11-27

---

## Entities

### 1. Opportunity (maps to `opportunities` table)

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| opportunity_id | INTEGER | PK, AUTOINCREMENT | Internal identifier |
| product_id | INTEGER | FK → products.product_id, NOT NULL | Owning product |
| cluster_id | INTEGER | FK → clusters.cluster_id, NOT NULL | Source cluster |
| opportunity_score | REAL | 20.0-100.0, CHECK | Final score (weighted_sum × 20) |
| frequency_score | INTEGER | 1-5, CHECK | Frequency dimension score |
| severity_score | INTEGER | 1-5, CHECK | Severity dimension score |
| segment_impact_score | INTEGER | 1-5, CHECK | Segment Impact dimension score |
| recency_score | INTEGER | 1-5, CHECK | Recency dimension score |
| business_relevance_score | INTEGER | 1-5, CHECK | Business Relevance dimension score |
| scoring_weights | TEXT | NOT NULL (JSON) | Weights used: {"frequency": 0.25, ...} |
| scoring_rationale | TEXT | NULLABLE | LLM-generated explanations per dimension |
| missing_information | TEXT | NULLABLE (JSON array) | Flags for missing data per dimension |
| status | TEXT | DEFAULT 'identified', CHECK (identified, reviewed, approved, rejected, archived) | Review workflow |
| created_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Last modification (triggered) |

**Indexes** (from schema.sql):
- `idx_opportunities_product_id` on `product_id`
- `idx_opportunities_cluster_id` on `cluster_id`
- `idx_opportunities_status` on `status`
- `idx_opportunities_score` on `opportunity_score DESC`

**Validation Rules**:
- `opportunity_score` ∈ [20.0, 100.0]
- Each dimension score ∈ [1, 5]
- `scoring_weights` must be valid JSON with keys matching 5 dimensions, values summing to 1.0
- `missing_information` must be valid JSON array of strings if not NULL

**State Transitions**:
```
identified → reviewed → approved → archived
identified → reviewed → rejected → archived
identified → archived (direct)
```

---

### 2. OpportunityEvidence (maps to `opportunity_evidence` table)

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| evidence_id | INTEGER | PK, AUTOINCREMENT | Internal identifier |
| opportunity_id | INTEGER | FK → opportunities.opportunity_id, NOT NULL | Owning opportunity |
| feedback_id | INTEGER | FK → feedback.feedback_id, NULLABLE | Supporting feedback (for direct_quote) |
| evidence_type | TEXT | NOT NULL, CHECK (direct_quote, aggregated_statistic, pattern_observation) | Evidence category |
| relevance_score | REAL | 0.0-1.0, CHECK | Relevance weight |
| note | TEXT | NULLABLE | Description of evidence |
| created_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Creation time |

**Indexes** (from schema.sql):
- `idx_opportunity_evidence_opportunity_id` on `opportunity_id`
- `idx_opportunity_evidence_feedback_id` on `feedback_id`

---

### 3. Cluster (existing, maps to `clusters` table)

**Relevant fields for scoring inputs**:

| Field | Type | Used For |
|-------|------|----------|
| cluster_id | INTEGER | PK, join key |
| product_id | INTEGER | Scope filter |
| feedback_count | INTEGER | Frequency dimension input |
| source_distribution | TEXT (JSON) | Not directly used |
| segment_distribution | TEXT (JSON) | Segment Impact input |
| first_observed_at | TIMESTAMP | Recency input (earliest) |
| last_observed_at | TIMESTAMP | Recency input (latest) |
| related_product_areas | TEXT (JSON) | Business Relevance input |
| cluster_confidence | REAL | Business Relevance input |
| status | TEXT | Only 'active' clusters scored |

**Scope Filter**: Only clusters where `status = 'active'` AND `product_id = active_product_id`

---

### 4. Feedback (existing, maps to `feedback` table)

**Relevant fields for evidence linking**:

| Field | Type | Used For |
|-------|------|----------|
| feedback_id | INTEGER | PK, join key for direct_quote evidence |
| product_id | INTEGER | Scope filter |
| feedback_text | TEXT | Source for direct_quote evidence |
| created_at | TIMESTAMP | Recency context |
| source | TEXT | Evidence metadata |
| customer_segment | TEXT | Segment context |

---

## Relationships

```
Product (1) ──────< (N) Opportunity
Opportunity (1) ───< (N) OpportunityEvidence
Opportunity (N) ──> (1) Cluster
Cluster (1) ──────< (N) ClusterFeedback >────── (N) Feedback
OpportunityEvidence (N) ──> (1) Feedback (for direct_quote)
```

---

## Configuration-Driven Parameters (from active ProductVibe)

| Parameter | Config Path | Default | Used By |
|-----------|-------------|---------|---------|
| frequency_weight | `vibe.scoring_weights.frequency` | 0.25 | Final score calculation |
| severity_weight | `vibe.scoring_weights.severity` | 0.25 | Final score calculation |
| segment_impact_weight | `vibe.scoring_weights.segment_impact` | 0.20 | Final score calculation |
| recency_weight | `vibe.scoring_weights.recency` | 0.10 | Final score calculation |
| business_relevance_weight | `vibe.scoring_weights.business_relevance` | 0.20 | Final score calculation |
| frequency_thresholds | `vibe.scoring.frequency_thresholds` | See research.md | Frequency calculator |
| severity_weights | `vibe.scoring.severity_weights` | See research.md | Severity calculator |
| high_value_segments | `vibe.scoring.high_value_segments` | From product context | Segment Impact calculator |
| recency_thresholds | `vibe.scoring.recency_thresholds` | See research.md | Recency calculator |

---

## Derived/Computed Fields (not stored, computed on read)

| Field | Computation |
|-------|-------------|
| opportunity.weighted_sum | Σ(dimension_score × weight) |
| opportunity.final_score | weighted_sum × 20 |
| opportunity.missing_information_count | LENGTH(missing_information array) |
| opportunity.is_fully_scored | missing_information_count == 0 |

---

## Dimension Score Detail (internal, for transparency)

Each dimension score internally tracks (not separately persisted, embedded in scoring_rationale):

| Field | Description |
|-------|-------------|
| raw_input | The cluster metadata value used (e.g., feedback_count=50) |
| score | The 1-5 score assigned |
| weight | The dimension weight (e.g., 0.25) |
| weighted_contribution | score × weight |
| reasoning | LLM or rule-based explanation |
| evidence_refs | References to supporting data |
| missing_data_flag | True if input data was missing/insufficient |

---

## Scoring Formula (PRD §5.71-5.77)

```
Weighted Sum = Σ(dimension_score_i × weight_i)  for i ∈ {frequency, severity, segment_impact, recency, business_relevance}

Opportunity Score = Weighted Sum × 20

Range: 20.0 - 100.0 (when all dimensions scored 1-5)
```

**Example**:
| Dimension | Score | Weight | Contribution |
|-----------|-------|--------|--------------|
| Frequency | 4 | 0.25 | 1.00 |
| Severity | 5 | 0.25 | 1.25 |
| Segment Impact | 3 | 0.20 | 0.60 |
| Recency | 4 | 0.10 | 0.40 |
| Business Relevance | 4 | 0.20 | 0.80 |
| **Weighted Sum** | | | **4.05** |
| **Final Score** | | | **81** |

---

## Missing Information Flags (JSON array)

Stored in `opportunities.missing_information`. Possible values:

```json
[
  "Feedback count unavailable",
  "Severity distribution unavailable", 
  "Segment distribution unavailable",
  "Observation dates unavailable",
  "Product area data unavailable"
]
```

Each flag corresponds to a dimension where input data was missing/insufficient.

---

## Migration Notes

**No schema migration needed** — `opportunities` and `opportunity_evidence` tables already exist in `schema.sql` with all required columns, indexes, and constraints. The `initialize_database()` migration logic in `connection.py` handles idempotent setup.