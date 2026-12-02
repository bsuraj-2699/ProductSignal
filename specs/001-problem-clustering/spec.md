# Feature Specification: Problem Clustering

**Feature Branch**: `001-problem-clustering`

**Created**: 2026-11-26

**Status**: Draft

**Input**: User description: "use STATUS.md to see the gaps which are not covered yet and start working on them and complete phase P0."

## User Scenarios & Testing

### User Story 1 - Group Similar Feedback into Problem Clusters (Priority: P1)

As a Product Manager, I want similar customer feedback to be automatically grouped into problem clusters so that I can see recurring problems instead of individual tickets.

**Why this priority**: This is the core "Problem Discovery" step in the ProductSignal workflow (PRD §8, step 10). Without clustering, users see thousands of individual feedback records instead of actionable problem themes. This unblocks Opportunity Scoring and Opportunity Briefs.

**Independent Test**: Can be fully tested by importing a known dataset (e.g., Kaggle support tickets), running clustering, and verifying that semantically similar feedback (e.g., "dashboard loads slowly", "reports take forever", "analytics page freezes") are grouped into a single cluster titled "Platform Performance" with correct feedback count, representative comments, and source distribution.

**Acceptance Scenarios**:

1. **Given** a product with 500 classified feedback records, **When** clustering is executed, **Then** feedback is grouped into clusters where each cluster contains semantically related feedback (cosine similarity ≥ configured threshold)
2. **Given** a cluster, **When** viewed in the UI, **Then** it displays: problem title, description, feedback count, 3-5 representative customer comments, source distribution, affected segments, first/last observed dates, related product areas, and cluster confidence
3. **Given** two feedback records with >0.85 similarity, **When** clustering runs, **Then** they are assigned to the same cluster
4. **Given** two feedback records with <0.60 similarity, **When** clustering runs, **Then** they are in different clusters

---

### User Story 2 - Inspect Cluster Evidence (Priority: P1)

As a Product Manager, I want to inspect the original customer feedback behind each cluster so that I can verify the clustering is accurate and understand the problem context.

**Why this priority**: Evidence traceability is a core principle (PRD §13.3, Constitution Principle IV). Users must be able to trace every cluster back to source feedback to trust the system.

**Independent Test**: Can be fully tested by clicking a cluster and seeing a list of all feedback records in that cluster with their original text, source, date, and classification details.

**Acceptance Scenarios**:

1. **Given** a cluster with 15 feedback records, **When** the user opens the cluster detail view, **Then** all 15 original feedback texts are accessible with their metadata
2. **Given** a cluster, **When** the user views representative comments, **Then** the displayed comments are verbatim quotes from the feedback records marked as `is_representative=true` in `cluster_feedback`

---

### User Story 3 - Configure Clustering Sensitivity (Priority: P2)

As a Product Manager, I want to adjust the similarity threshold so that I can control how granular or broad the problem clusters are.

**Why this priority**: The PRD (Feature 4, §438) requires "configurable similarity threshold." Different products and datasets need different clustering granularity.

**Independent Test**: Can be fully tested by changing the similarity threshold in the active vibe config (saas.yaml) from 0.75 to 0.85, re-running clustering, and observing fewer, tighter clusters.

**Acceptance Scenarios**:

1. **Given** the active vibe has `similarity_threshold: 0.75`, **When** clustering runs, **Then** clusters form at ≥0.75 cosine similarity
2. **Given** the user updates the vibe config to `similarity_threshold: 0.85`, **When** clustering is re-run, **Then** new clusters respect the higher threshold (fewer clusters, higher intra-cluster similarity)

---

### User Story 4 - Manual Cluster Correction (Priority: P2)

As a Product Manager, I want to manually correct cluster assignments (merge, split, reassign) so that I can fix AI grouping errors.

**Why this priority**: PRD Feature 4 (§440) requires "Manual correction of cluster assignments." This is also a P1 feature in MVP Scope (§1054).

**Independent Test**: Can be fully tested by selecting two clusters and merging them, or selecting feedback records and moving them to a different cluster, with changes persisted to database.

**Acceptance Scenarios**:

1. **Given** two clusters that should be one, **When** the user merges them, **Then** all feedback records are reassigned to the merged cluster and the old cluster is marked `status='merged'`
2. **Given** a cluster with unrelated feedback, **When** the user moves specific records to another cluster, **Then** those records' `cluster_feedback` entries are updated and cluster counts recalculated
3. **Given** a cluster split operation, **When** the user splits a cluster by selecting a subset of records, **Then** a new cluster is created with those records and both clusters have updated counts

---

## Requirements

### Functional Requirements

- **FR-001**: System MUST generate embeddings for all classified feedback records using the configured embedding model (Sentence Transformers)
- **FR-002**: System MUST calculate pairwise cosine similarity between feedback embeddings
- **FR-003**: System MUST group feedback into clusters using the similarity threshold from the active Product Vibe config (default 0.75)
- **FR-004**: System MUST enforce minimum cluster size from vibe config (default 2) — singletons remain unclustered
- **FR-005**: System MUST enforce maximum cluster count from vibe config (default 50) — excess clusters merged or lowest-confidence dropped
- **FR-006**: System MUST select representative feedback for each cluster using the configured strategy (default: centroid — record closest to cluster centroid in embedding space)
- **FR-007**: System MUST compute and store for each cluster: problem title, problem description, feedback count, source distribution (JSON), segment distribution (JSON), first/last observed dates, related product areas (JSON), cluster confidence (0-1)
- **FR-008**: System MUST persist cluster assignments in `cluster_feedback` table with similarity_score and is_representative flag
- **FR-009**: System MUST allow users to view all clusters for the active product with summary statistics
- **FR-010**: System MUST allow users to drill into a cluster to see all member feedback with original text and metadata
- **FR-011**: System MUST allow users to merge two clusters into one
- **FR-012**: System MUST allow users to move individual feedback records between clusters
- **FR-013**: System MUST allow users to split a cluster by creating a new cluster from a subset of its records
- **FR-014**: System MUST update cluster metadata (counts, dates, distributions) automatically after any manual correction
- **FR-015**: System MUST mark clusters with status: `active` (default), `merged`, `split`, `archived`
- **FR-016**: System MUST support re-running clustering (which archives existing active clusters and creates new ones)
- **FR-017**: System MUST process embeddings in batches to handle 500+ records without memory issues
- **FR-018**: System MUST show clustering progress in the UI (records processed, clusters formed)

### Key Entities

- **Cluster**: A group of semantically similar feedback records representing a recurring customer problem. Attributes: problem_title, problem_description, feedback_count, source_distribution, segment_distribution, first_observed_at, last_observed_at, related_product_areas, cluster_confidence, status, created_at, updated_at
- **ClusterFeedback**: Many-to-many mapping between clusters and feedback records. Attributes: cluster_id, feedback_id, similarity_score (0-1), is_representative (boolean), assigned_at
- **Feedback**: Original customer feedback record (existing entity). Has embedding vector (stored separately or in vector index)

---

## Success Criteria

### Measurable Outcomes

- **SC-001**: Clustering completes for 500 feedback records in under 60 seconds on local hardware (M1/M2 Mac or equivalent)
- **SC-002**: At least 80% of clustered feedback records have cosine similarity ≥0.75 to their cluster centroid (precision target from PRD §14.3)
- **SC-003**: At least 70% of feedback records are assigned to a cluster (coverage target from PRD §14.3)
- **SC-004**: Users can inspect cluster evidence and verify correctness in under 30 seconds per cluster
- **SC-005**: Manual cluster corrections (merge, move, split) persist and are reflected in cluster metadata within 2 seconds
- **SC-006**: Re-running clustering with a different threshold produces measurably different cluster granularity (fewer clusters at higher threshold)

---

## Assumptions

- **Embedding Model**: Uses `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, fast, good quality) as default; configurable via vibe config
- **Vector Search**: Uses FAISS (in-memory, no separate service) for similarity search; ChromaDB as alternative if persistence needed
- **Batch Size**: Embedding generation processes 32 records per batch (configurable)
- **Scope**: Only active feedback records (linked to active product) are clustered
- **Scope**: Only feedback with `classification_status='active'` is clustered (superseded classifications excluded)
- **Unclustered Records**: Feedback that doesn't meet minimum similarity to any cluster remains unassigned (available for future clustering runs)
- **Product Vibe Config**: Clustering parameters (threshold, min_size, max_clusters, representative_selection) are read from active vibe's `clustering` section
- **Existing Schema**: Database tables `clusters` and `cluster_feedback` already exist with all required columns (per STATUS.md)
- **UI Framework**: New Streamlit page at `src/productsignal/app/pages/3_Problem_Clustering.py`

---

## Edge Cases

- What happens when all feedback is dissimilar (no pairs exceed threshold)? → Each record forms its own cluster if min_cluster_size=1, otherwise all remain unclustered
- What happens when feedback records have identical embeddings? → They are clustered together with similarity_score=1.0
- How does system handle clustering when new feedback is imported after initial run? → New records are embedded and assigned to existing clusters if similarity ≥ threshold; otherwise remain unclustered until next full re-run
- What if max_clusters is reached before all feedback is clustered? → Lowest-confidence clusters are merged or unclustered records are left as singletons
- How are clusters named (problem_title)? → Generated by LLM from representative feedback texts; user can edit
- What happens to cluster_feedback rows when a cluster is merged? → Reassigned to target cluster; source cluster status='merged'
- Can a feedback record belong to multiple clusters? → No, `cluster_feedback` has composite primary key (cluster_id, feedback_id) — each feedback assigned to at most one cluster