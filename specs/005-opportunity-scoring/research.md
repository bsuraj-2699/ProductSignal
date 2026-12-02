# Research: Opportunity Scoring

**Feature**: Opportunity Scoring (specs/005-opportunity-scoring/)
**Date**: 2026-11-28

---

## 1. Dimension Score Mapping Rules

### Decision: Rule-based mapping from cluster metadata to 1-5 scores for each dimension

### Rationale:
- Must be deterministic (Constitution Principle II)
- Must use cluster metadata as specified in PRD (feedback_count, severity_distribution, segment_distribution, first/last observed dates, related_product_areas)
- Must handle missing data gracefully with explicit flags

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
- Strategic alignment: simplified to 3 (neutral) for MVP; could use product_context primary_use_case matching

*If no product areas → score based on confidence only, flag "Partial Data"*

---

## 2. LLM Prompt Design for Score Rationale

### Decision: Structured prompt per cluster, requesting dimension scores with evidence citations

### Prompt Structure:

```python
SYSTEM_PROMPT = """You are a product prioritization analyst. Given cluster metadata, recommend dimension scores (1-5) with evidence-based reasoning.

RULES:
- Scores must be integers 1-5
- Reasoning must be grounded ONLY in the provided metadata
- Evidence refs must reference specific metadata fields (e.g., "feedback_count=50", "severity_distribution.high=30")
- Output JSON only with exact structure specified"""

USER_PROMPT_TEMPLATE = """CLUSTER METADATA:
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

### Output Format (JSON):

```json
{
  "recommendations": [
    {"dimension": "frequency", "score": 4, "reasoning": "...", "evidence_refs": ["feedback_count=50"]},
    {"dimension": "severity", "score": 5, "reasoning": "...", "evidence_refs": ["severity_distribution.high=30"]},
    {"dimension": "segment_impact", "score": 3, "reasoning": "...", "evidence_refs": ["segment_distribution.enterprise=40"]},
    {"dimension": "recency", "score": 4, "reasoning": "...", "evidence_refs": ["last_observed_at=2024-01-15"]},
    {"dimension": "business_relevance", "score": 4, "reasoning": "...", "evidence_refs": ["related_product_areas=dashboard,reports"]}
  ],
  "overall_rationale": "Cluster represents a high-priority performance issue affecting enterprise customers...",
  "confidence": 0.85
}
```

### Rationale:
- Reuses existing `LLMProvider` infrastructure (Ollama + FakeProvider)
- Structured JSON output validated by Pydantic
- Evidence refs enable traceability (Constitution Principle 5)
- Temperature 0.1 for consistency

---

## 2. LLM Prompt Design for Score Rationale (continued)

### Implementation Details:

```python
class LLMScoreAdvisorImpl:
    def __init__(self, provider: LLMProvider, vibe: ProductVibe):
        self._provider = provider
        self._vibe = vibe
    
    def advise(self, cluster_metadata, vibe, product_context=None):
        # Format prompt with cluster metadata and product context
        # Call provider.generate() with low temperature (0.1)
        # Parse and validate JSON response
        # Return ScoreAdvisorResult with 5 recommendations + overall_rationale + confidence
```

### Test Contract (Fake Advisor):

```python
class FakeLLMScoreAdvisor:
    def __init__(self, fixed_result: ScoreAdvisorResult = None):
        self._fixed = fixed_result
        self.recorded_calls = []
    
    def advise(self, cluster_metadata, vibe, product_context=None):
        self.recorded_calls.append({...})
        if self._fixed: return self._fixed
        # Default: recommend scores matching rule-based calculators
        return ScoreAdvisorResult(...)
```

---

## 2. LLM Prompt Design for Score Rationale (continued)

### Error Handling:
- JSON parse failure → `LLMAdvisorError` with parse details
- Invalid dimensions → `LLMAdvisorError` 
- Invalid scores (not 1-5) → `LLMAdvisorError`
- Missing dimensions → `LLMAdvisorError`
- LLM provider errors (timeout, connection, auth) → propagate as `LLMAdvisorError`

### Fallback Behavior:
- If LLM unavailable or fails → use rule-based scores only, rationale = "Rule-based scoring (LLM unavailable)"
- LLM confidence defaults to 0.0 when unavailable

---

## 3. Tie-Breaking Strategy

### Decision: Multi-level deterministic tie-breaking

### Order:
1. Higher `severity_score` (more severe problems first)
2. Higher `frequency_score` (more reported problems first)
3. Earlier `first_observed_at` (longer-standing problems first)
4. Higher `cluster_confidence` (more reliable clusters first)
4. Lower `cluster_id` (deterministic fallback)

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

### Implementation:
- During scoring, create `OpportunityEvidence` records linking opportunity → feedback/cluster
- `direct_quote`: Use cluster's representative feedback (centroid/medoid)
- `aggregated_statistic`: Auto-generated from cluster metadata
- `pattern_observation`: Post-processing step identifying cross-cluster patterns

---

## Summary of Decisions

| Topic | Decision | Key Reason |
|-------|----------|------------|
| Dimension Mapping | Rule-based thresholds/weighted avg | Deterministic, uses cluster metadata |
| LLM Rationale | Structured JSON prompt per cluster | Reuses existing LLM infra, enables traceability |
| Tie-Breaking | Severity → Frequency → Recency → Confidence → ID | Aligns with product intuition, fully deterministic |
| Missing Data | Conservative defaults (1 or 3) + explicit flags | Prevents score inflation, enables transparency |
| Evidence Linking | 3 types (direct_quote, aggregated_statistic, pattern_observation) | Matches PRD schema, supports traceability |

---

## Next Steps

Proceed to Phase 1: Create `data-model.md`, `contracts/`, and `quickstart.md`.