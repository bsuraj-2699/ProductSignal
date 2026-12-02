# Feature Specification: Opportunity Scoring

**Feature Branch**: `005-opportunity-scoring`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "continue with Opportunity Scoring (next P0 feature in STATUS.md). Read the scoring section of ProductSignal_PRD_V2.md and implement exactly what it defines. Scoring must be deterministic Python, not LLM output. Use the existing clusters and evidence as inputs. Do not change clustering code. Do not build Opportunity Brief Generation yet."

## User Scenarios & Testing

### User Story 1 - Score Opportunities from Clusters (Priority: P1)

As a Product Manager, I want to see all identified problem clusters ranked by a deterministic opportunity score so that I can quickly identify which problems deserve product attention first.

**Why this priority**: This is the core prioritization step in the ProductSignal workflow (PRD §8, step 12). Without scoring, users see clusters but cannot prioritize them. This unblocks Opportunity Brief Generation (Feature 6).

**Independent Test**: Can be fully tested by creating clusters with known metadata (feedback counts, severity distributions, segment distributions, dates, product areas), running scoring, and verifying that each cluster receives a deterministic score between 20-100 matching the PRD formula exactly.

**Acceptance Scenarios**:

1. **Given** a product with 5 clusters with varying metadata, **When** scoring is executed, **Then** each cluster receives an opportunity score between 20-100 and clusters are sorted by score descending
2. **Given** a cluster with feedback_count=50, severity_distribution={high: 30, medium: 20}, segment_distribution={enterprise: 40, smb: 10}, first_observed=30 days ago, **When** scoring runs, **Then** the score is computed deterministically using the PRD formula and all 5 dimension scores are visible
3. **Given** two clusters with identical metadata, **When** scoring runs, **Then** they receive identical scores (deterministic)
4. **Given** a cluster missing segment data, **When** scoring runs, **Then** the segment_impact dimension is scored based on available data and missing information is flagged

---

### User Story 2 - Inspect Score Breakdown (Priority: P1)

As a Product Manager, I want to see the individual dimension scores (frequency, severity, segment impact, recency, business relevance) for each opportunity so that I understand why it received its score.

**Why this priority**: PRD §5.4 requires "Show the individual dimension scores" and "Explain scoring assumptions." Transparency is essential for trust in the prioritization.

**Independent Test**: Can be fully tested by clicking an opportunity and verifying all 5 dimension scores (1-5 each), their weights, the weighted calculation, and the final score are displayed.

**Acceptance Scenarios**:

1. **Given** an opportunity with score 76, **When** the user views the score breakdown, **Then** they see: Frequency=4 (25%), Severity=5 (25%), Segment Impact=3 (20%), Recency=4 (10%), Business Relevance=4 (20%), Weighted Sum=3.8, Final Score=76
2. **Given** a dimension with missing data, **When** viewing the breakdown, **Then** the dimension shows "Insufficient Data" with explanation of what data is missing
3. **Given** the scoring rationale, **When** viewing the opportunity, **Then** the LLM-generated explanation for each dimension score is displayed

---

### User Story 3 - Configure Scoring Weights (Priority: P2)

As a Product Manager, I want to adjust the scoring weights to match my product's priorities so that the scoring reflects my team's values.

**Why this priority**: The PRD (Feature 5, §16) lists "Custom scoring weights" as P2. Different products and teams have different priorities.

**Independent Test**: Can be fully tested by changing weights in the vibe config (e.g., Frequency 30%, Severity 20%), re-running scoring, and observing different rankings.

**Acceptance Scenarios**:

1. **Given** the active vibe has default weights (Frequency 25%, Severity 25%, Segment Impact 20%, Recency 10%, Business Relevance 20%), **When** scoring runs, **Then** these weights are used
2. **Given** the user updates the vibe config to Frequency 30%, Severity 20%, **When** scoring is re-run, **Then** new weights are used and rankings may change
3. **Given** weights that don't sum to 1.0, **When** the vibe config is loaded, **Then** validation rejects the config with a clear error

---

### User Story 4 - Trace Score to Evidence (Priority: P1)

As a Product Manager, I want to trace each dimension score back to the supporting cluster metadata so that I can verify the scoring is evidence-based.

**Why this priority**: PRD §5.4 requires "Every opportunity can be traced to supporting feedback" and "Missing information is clearly disclosed." This is core to the evidence-backed principle.

**Independent Test**: Can be fully tested by viewing an opportunity's score breakdown and clicking through to see the cluster metadata (feedback count, severity distribution, segment distribution, date range, product areas) that drove each dimension score.

**Acceptance Scenarios**:

1. **Given** an opportunity with Frequency=5, **When** the user inspects the frequency dimension, **Then** they see the raw feedback count (e.g., "50 feedback records") and the scoring threshold that maps count→5
2. **Given** an opportunity with Segment Impact=3, **When** the user inspects the segment dimension, **Then** they see the segment distribution (e.g., "Enterprise: 40, SMB: 10") and how it maps to the score
3. **Given** missing segment data, **When** the user inspects the segment dimension, **Then** it shows "Segment data unavailable for 60% of feedback — score based on partial data"

---

## Requirements

### Functional Requirements

- **FR-001**: System MUST calculate opportunity scores for all active clusters of the active product using the deterministic PRD formula
- **FR-002**: System MUST compute 5 dimension scores (1-5 each): Frequency, Severity, Segment Impact, Recency, Business Relevance
- **FR-003**: System MUST apply the PRD weights: Frequency 25%, Severity 25%, Segment Impact 20%, Recency 10%, Business Relevance 20%
- **FR-004**: System MUST compute final score as: `Score = (Σ dimension_score × weight) × 20`, yielding range 20-100
- **FR-005**: System MUST use cluster metadata as inputs: feedback_count, severity_distribution, segment_distribution, first_observed_at, last_observed_at, related_product_areas
- **FR-006**: System MUST allow LLM to recommend dimension scores with explanations, but Python MUST compute the final score
- **FR-007**: System MUST display individual dimension scores, weights, weighted calculation, and final score for each opportunity
- **FR-008**: System MUST rank opportunities by final score descending
- **FR-009**: System MUST flag missing data for any dimension and disclose it in the score breakdown
- **FR-010**: System MUST store scoring weights used for each opportunity (for audit/reproducibility)
- **FR-011**: System MUST store scoring rationale (LLM explanations) for each dimension
- **FR-012**: System MUST store missing information flags per opportunity
- **FR-013**: System MUST support re-running scoring when cluster metadata changes
- **FR-014**: System MUST read scoring weights from active vibe config (saas.yaml)
- **FR-015**: System MUST validate that scoring weights sum to 1.0 (enforced by vibe config model)
- **FR-016**: System MUST provide scoring transparency: show raw inputs, dimension scores, weights, calculation steps, and final score
- **FR-017**: System MUST allow manual review/approval of opportunities before brief generation

### Key Entities

- **Opportunity**: A prioritized product opportunity derived from a cluster. Attributes: opportunity_score (20-100), frequency_score (1-5), severity_score (1-5), segment_impact_score (1-5), recency_score (1-5), business_relevance_score (1-5), scoring_weights (JSON), scoring_rationale (text), missing_information (JSON array), status (identified/reviewed/approved/rejected/archived)
- **OpportunityEvidence**: Links opportunities to supporting feedback records. Attributes: evidence_type (direct_quote/aggregated_statistic/pattern_observation), relevance_score (0-1), note
- **Cluster** (existing): Source of metadata for scoring. Provides: feedback_count, severity_distribution, segment_distribution, first_observed_at, last_observed_at, related_product_areas, cluster_confidence

## Success Criteria

### Measurable Outcomes

- **SC-001**: Scoring completes for 50 clusters in under 5 seconds
- **SC-002**: All opportunity scores are reproducible — same inputs produce identical scores
- **SC-003**: Final scores always fall within 20-100 range
- **SC-004**: Weighted sum calculation is mathematically correct for all test cases
- **SC-005**: Missing data is flagged for 100% of dimensions where input data is unavailable
- **SC-006**: Score breakdown shows all 5 dimensions with raw inputs, scores (1-5), weights, and weighted contribution
- **SC-007**: Opportunities ranked by score descending; ties broken consistently
- **SC-008**: Re-running scoring with same cluster metadata produces identical scores (deterministic)

## Assumptions

- **Cluster Metadata Available**: Clusters have been created with metadata populated (feedback_count, severity_distribution, segment_distribution, first/last observed dates, related_product_areas)
- **Active Product**: User has an active product with clusters in the database
- **Vibe Config Loaded**: SaaS vibe configuration with scoring weights is loaded and valid
- **Severity Distribution**: Clusters have severity_distribution populated from classified feedback (counts per severity level)
- **Segment Distribution**: Clusters have segment_distribution populated where customer_segment data exists
- **Date Range**: Clusters have first_observed_at and last_observed_at from feedback timestamps
- **Product Areas**: Clusters have related_product_areas populated from classified feedback
- **Scoring Weights**: Default weights from saas.yaml (Frequency 25%, Severity 25%, Segment Impact 20%, Recency 10%, Business Relevance 20%)
- **LLM Role**: LLM provides recommended scores + explanations; Python computes final score
- **Product Areas**: Clusters have related_product_areas for business relevance assessment

---

## Edge Cases

- What happens when a cluster has no severity distribution? → Severity dimension scored based on available data or flagged as missing
- What happens when segment_distribution is empty? → Segment Impact dimension flagged as "Insufficient Data"
- What happens when all feedback is from same day? → Recency score based on that single date
- What happens when weights don't sum to 1.0? → Vibe config validation prevents this at load time
- What happens if a cluster has 0 feedback_count? → Should not happen (min_cluster_size=2), but would score Frequency=1
- How are ties broken? → Consistent tie-breaking: higher severity_score, then higher frequency_score, then earlier first_observed_at
- What if business relevance has no product area data? → Scored based on cluster confidence and product area overlap
- Can scores be manually overridden? → No (deterministic), but opportunities can be rejected/archived