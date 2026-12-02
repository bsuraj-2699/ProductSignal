# Research: Opportunity Scoring

**Feature**: Opportunity Scoring (specs/003-opportunity-scoring/)
**Date**: 2026-11-27

---

## 1. Dimension Score Mapping Rules

### Decision: Rule-based mapping from cluster metadata to 1-5 scores

### Rationale:
- Must be deterministic (Constitution Principle II)
- Must use cluster metadata as specified in PRD
- Must handle missing data gracefully with flags

### Frequency (feedback_count → 1-5)

| Score | Feedback Count | Rationale |
|-------|---------------|-----------|
| 1 | 1-2 | Minimal reports |
| 2 | 3-5 | Low occurrence |
| 3 | 6-15 | Moderate occurrence |
| 4 | 16-40 | High occurrence |
| 5 | 41+ | Very high occurrence |

*Thresholds based on typical SaaS feedback volumes; configurable via vibe if needed.*

### Severity (severity_distribution → 1-5)

**Algorithm**: Weighted average of severity levels, mapped to 1-5

| Severity Level | Weight |
|----------------|--------|
| critical | 5 |
| high | 4 |
| medium | 3 |
| low | 2 |
| (none) | 1 |

**Calculation**: 
```
weighted_avg = Σ(count_severity × weight) / total_count
score = round(weighted_avg) clamped to 1-5
```

*If no severity distribution → score=1, flag "Insufficient Data"*

### Segment Impact (segment_distribution → 1-5)

**Algorithm**: Based on concentration of high-value segments

| Score | Criteria |
|-------|----------|
| 5 | >70% from high-value segments (enterprise, strategic) |
| 4 | 50-70% from high-value segments |
| 3 | 30-50% from high-value segments, or diverse segments |
| 2 | <30% from high-value segments, mostly low-value |
| 1 | No segment data available, or only low-value segments |

*High-value segments defined in product context (target_customers); if segment_distribution empty → score=1, flag "Insufficient Data"*

### Recency (first_observed_at, last_observed_at → 1-5)

**Algorithm**: Based on days since last observation

| Score | Days Since Last Observation |
|-------|----------------------------|
| 5 | 0-7 days (this week) |
| 4 | 8-30 days (this month) |
| 3 | 31-90 days (this quarter) |
| 2 | 91-180 days (last 6 months) |
| 1 | >180 days (older) |

*If no dates available → score=3 (neutral), flag "Insufficient Data"*

### Business Relevance (related_product_areas, cluster_confidence, product context → 1-5)

**Algorithm**: Multi-factor scoring

| Factor | Weight |
|--------|--------|
| Product area overlap with core features | 40% |
| Cluster confidence | 30% |
| Strategic alignment (from product context) | 30% |

**Scoring**:
- Product area overlap: % of cluster's related_product_areas that match product's key_features
- Cluster confidence: direct mapping (0.8+ → 5, 0.6-0.8 → 4, 0.4-0.6 → 3, 0.2-0.4 → 2, <0.2 → 1)
- Strategic alignment: manual input from product context (key_features, primary_use_case)

*If no product areas → score based on confidence only, flag "Partial Data"*

---

## 2. LLM Prompt Design for Score Rationale

### Decision: Structured prompt per cluster, requesting dimension recommendations with evidence citations

### Prompt Structure:

```python
SYSTEM_PROMPT = """You are a product prioritization analyst. Given cluster metadata, recommend dimension scores (1-5) with evidence-based reasoning.

OUTPUT: JSON with keys: frequency, severity, segment_impact, recency, business_relevance
Each key maps to: {"score": int, "reasoning": str, "evidence_refs": [str]}"""

USER_PROMPT = """CLUSTER METADATA:
- Feedback Count: {feedback_count}
- Severity Distribution: {severity_distribution}
- Segment Distribution: {segment_distribution}
- First Observed: {first_observed_at}
- Last Observed: {last_observed_at}
- Related Product Areas: {related_product_areas}
- Cluster Confidence: {cluster_confidence}

PRODUCT CONTEXT:
- Product: {product_name}
- Key Features: {key_features}
- Target Customers: {target_customers}
- Primary Use Case: {primary_use_case}

Recommend scores (1-5) for each dimension with reasoning grounded in the metadata above.
Respond with JSON only."""
```

### Rationale:
- Reuses existing `LLMProvider` infrastructure (Ollama + FakeProvider)
- Structured JSON output validated by Pydantic
- Evidence refs enable traceability (Constitution Principle 5)
- Temperature 0.1 for consistency

---

## 3. Tie-Breaking Strategy

### Decision: Multi-level deterministic tie-breaking

**Order**:
1. Higher `severity_score` (more severe problems first)
2. Higher `frequency_score` (more reported problems first)
3. Earlier `first_observed_at` (longer-standing problems first)
4. Higher `cluster_confidence` (more reliable clusters first)
5. Lower `cluster_id` (deterministic fallback)

### Rationale:
- Aligns with product intuition: severe + frequent + long-standing = highest priority
- Fully deterministic — no randomness
- Uses existing cluster metadata fields

---

## 4. Missing Data Handling

### Decision: Per-dimension default + explicit flag

| Dimension | Default Score | Missing Flag |
|-----------|---------------|--------------|
| Frequency | 1 (minimum) | "Feedback count unavailable" |
| Severity | 1 (minimum) | "Severity distribution unavailable" |
| Segment Impact | 1 (minimum) | "Segment distribution unavailable" |
| Recency | 3 (neutral) | "Observation dates unavailable" |
| Business Relevance | 2 (low) | "Product area data unavailable" |

**Implementation**: Each dimension calculator returns `DimensionScore(score, reasoning, missing_data_flag, evidence_refs)`. The `missing_information` array on Opportunity aggregates all flags.

### Rationale:
- Conservative defaults prevent inflated scores from missing data (Constitution Principle II)
- Explicit flags enable transparency (PRD §5.4)
- Neutral recency default avoids biasing old/new problems

---

## 5. Evidence Linking Strategy

### Decision: Populate `opportunity_evidence` with three evidence types

| Evidence Type | Source | Description |
|---------------|--------|-------------|
| `direct_quote` | Representative feedback from cluster | Verbatim customer quotes supporting the problem |
| `aggregated_statistic` | Cluster metadata | e.g., "50 feedback records, 70% high severity" |
| `pattern_observation` | Cross-cluster analysis | e.g., "3 clusters share 'performance' product area" |

**Implementation**: During scoring, create `OpportunityEvidence` records linking opportunity → feedback/cluster IDs with relevance scores.

### Rationale:
- Matches PRD §12 `opportunity_evidence` entity design
- Supports evidence traceability (Constitution Principle 5)
- Enables UI to show "why this score" with concrete evidence

---

## Summary of Decisions

| Topic | Decision | Key Reason |
|-------|----------|------------|
| Dimension Mapping | Rule-based thresholds (frequency), weighted avg (severity), concentration (segment), recency decay (recency), multi-factor (business) | Deterministic, uses cluster metadata, handles missing data |
| LLM Rationale | Structured JSON prompt per cluster with evidence citations | Reuses existing LLM infra, enables traceability |
| Tie-Breaking | Severity → Frequency → Recency → Confidence → ID | Aligns with product priority intuition, fully deterministic |
| Missing Data | Conservative defaults + explicit flags | Prevents score inflation, enables transparency |
| Evidence Linking | Three types (direct_quote, aggregated_statistic, pattern_observation) | Matches PRD schema, supports evidence traceability |

---

## Next Steps

Proceed to Phase 1: Create `data-model.md`, `contracts/`, and `quickstart.md`.