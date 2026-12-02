# Data Model: Problem Clustering

**Feature**: Problem Clustering (specs/001-problem-clustering/)
**Date**: 2026-11-26

---

## Entities

### 1. Cluster (maps to `clusters` table)

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| cluster_id | INTEGER | PK, AUTOINCREMENT | Internal identifier |
| product_id | INTEGER | FK → products.product_id, NOT NULL | Owning product |
| problem_title | TEXT | NOT NULL | Human-readable cluster name (e.g., "Platform Performance") |
| problem_description | TEXT | NULLABLE | Detailed problem summary |
| feedback_count | INTEGER | DEFAULT 0, ≥0 | Number of feedback records in cluster |
| source_distribution | TEXT | NULLABLE (JSON) | `{"email": 10, "chat": 5, "phone": 3}` |
| segment_distribution | TEXT | NULLABLE (JSON) | `{"enterprise": 12, "smb": 6}` |
| first_observed_at | TIMESTAMP | NULLABLE | Earliest feedback.created_at in cluster |
| last_observed_at | TIMESTAMP | NULLABLE | Latest feedback.created_at in cluster |
| related_product_areas | TEXT | NULLABLE (JSON) | `["dashboard", "reports", "analytics"]` |
| cluster_confidence | REAL | 0.0–1.0, CHECK | Mean intra-cluster similarity |
| status | TEXT | DEFAULT 'active', CHECK (active, merged, split, archived) | Lifecycle state |
| created_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Last modification (triggered) |

**Indexes** (from schema.sql):
- `idx_clusters_product_id` on `product_id`
- `idx_clusters_status` on `status`

**Validation Rules**:
- `feedback_count` must equal count of `cluster_feedback` rows for this cluster
- `cluster_confidence` ∈ [0.0, 1.0]
- `status` ∈ {'active', 'merged', 'split', 'archived'}
- `source_distribution`, `segment_distribution`, `related_product_areas` must be valid JSON if not NULL

**State Transitions**:
```
active → merged     (when merged into another cluster)
active → split      (when split into multiple clusters)
active → archived   (when re-clustering runs, or manually archived)
merged → (terminal)
split → (terminal)
archived → (terminal)
```

---

### 2. ClusterFeedback (maps to `cluster_feedback` table)

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| cluster_id | INTEGER | PK, FK → clusters.cluster_id, NOT NULL | Cluster reference |
| feedback_id | INTEGER | PK, FK → feedback.feedback_id, NOT NULL | Feedback reference |
| similarity_score | REAL | 0.0–1.0, CHECK | Cosine similarity to cluster centroid |
| is_representative | BOOLEAN | DEFAULT FALSE | True for centroid-closest record(s) |
| assigned_at | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Assignment time |

**Indexes** (from schema.sql):
- `idx_cluster_feedback_feedback_id` on `feedback_id`
- `idx_cluster_feedback_representative` on `is_representative`

**Constraints**:
- Composite PK (`cluster_id`, `feedback_id`) → each feedback in at most one cluster
- `similarity_score` ∈ [0.0, 1.0]
- Exactly one record per cluster should have `is_representative=true` (enforced by service logic)

---

### 3. Feedback (existing, maps to `feedback` table)

**Relevant fields for clustering**:
| Field | Type | Notes |
|-------|------|-------|
| feedback_id | INTEGER | PK |
| product_id | INTEGER | FK → products |
| feedback_text | TEXT | Source for embedding generation |
| created_at | TIMESTAMP | Used for first/last observed dates |
| source | TEXT | Used for source_distribution |
| customer_segment | TEXT | Used for segment_distribution |

**Clustering Scope Filter**:
- Only feedback where `product_id = active_product_id`
- Only feedback with active classification (`classifications.classification_status = 'active'`)
- Only feedback not already in an active cluster (or re-run archives all first)

---

### 4. Embedding Vector (transient, not persisted in MVP)

| Aspect | Decision |
|--------|----------|
| Storage | Not persisted — regenerated each clustering run from `feedback.feedback_text` |
| Model | `sentence-transformers/all-MiniLM-L6-v2` (384-dim, normalized) |
| Format | NumPy array `float32` shape (n_records, 384) |
| Normalization | L2-normalized for cosine similarity via inner product |

---

## Relationships

```
Product (1) ──────< (N) Cluster
Cluster (1) ──────< (N) ClusterFeedback >────── (N) Feedback
Product (1) ──────< (N) Feedback
```

- Each cluster belongs to exactly one product
- Each cluster has N feedback records via ClusterFeedback
- Each feedback belongs to at most one active cluster (enforced by composite PK + service logic)
- Feedback can be unclustered (no ClusterFeedback row)

---

## Configuration-Driven Parameters (from active ProductVibe)

| Parameter | Config Path | Default | Used By |
|-----------|-------------|---------|---------|
| similarity_threshold | `vibe.clustering.similarity_threshold` | 0.75 | Graph edge creation |
| min_cluster_size | `vibe.clustering.min_cluster_size` | 2 | Component filtering |
| max_clusters | `vibe.clustering.max_clusters` | 50 | Cluster count limiting |
| representative_selection | `vibe.clustering.representative_selection` | "centroid" | Representative selection strategy |
| embedding_model | `vibe.clustering.embedding_model` | "all-MiniLM-L6-v2" | Embedding generation |
| batch_size | `vibe.clustering.batch_size` | 32 | Embedding batch processing |

---

## Derived/Computed Fields (not stored, computed on read)

| Field | Computation |
|-------|-------------|
| cluster.feedback_count | `COUNT(*) FROM cluster_feedback WHERE cluster_id = ?` |
| cluster.source_distribution | Aggregate `feedback.source` for cluster members |
| cluster.segment_distribution | Aggregate `feedback.customer_segment` for cluster members |
| cluster.first_observed_at | `MIN(feedback.created_at)` for cluster members |
| cluster.last_observed_at | `MAX(feedback.created_at)` for cluster members |
| cluster.related_product_areas | Aggregate `classifications.inferred_product_area` for cluster members |
| cluster.cluster_confidence | `AVG(cluster_feedback.similarity_score)` for cluster members |

---

## Cluster Naming (LLM-Generated)

**Input**: 3-5 representative feedback texts (verbatim)
**Output**: 
- `problem_title`: ≤80 chars, SaaS-focused (e.g., "Dashboard Load Performance")
- `problem_description`: ≤300 chars, evidence-grounded

**Prompt Contract**: Structured JSON output validated by Pydantic (see `contracts/cluster_namer.py`)

---

## Edge Case Handling

| Scenario | Handling |
|----------|----------|
| No feedback meets threshold | All feedback remains unclustered; zero clusters created |
| All feedback identical | Single cluster with all records; similarity_score=1.0 |
| max_clusters reached | Merge lowest-confidence clusters until ≤ max_clusters |
| Feedback has no active classification | Excluded from clustering scope |
| New feedback imported after clustering | Remains unclustered until next "Run Clustering" |
| Cluster merged | Source cluster status='merged'; ClusterFeedback rows reassigned to target |
| Cluster split | New cluster created (status='active'); subset of ClusterFeedback rows moved |

---

## Migration Notes

**No schema migration needed** — `clusters` and `cluster_feedback` tables already exist in `schema.sql` with all required columns, indexes, and constraints. The `initialize_database()` migration logic in `connection.py` handles idempotent setup.