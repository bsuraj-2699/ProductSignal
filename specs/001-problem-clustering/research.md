# Research: Problem Clustering

**Feature**: Problem Clustering (specs/001-problem-clustering/)
**Date**: 2026-11-26

---

## 1. FAISS vs ChromaDB for Embedded Vector Search

### Decision: FAISS (faiss-cpu)

### Rationale:
- **Performance**: FAISS is optimized for similarity search with CPU/GPU; significantly faster for pure k-NN search
- **Simplicity**: No separate process/service; pure Python library with NumPy arrays
- **Memory**: In-memory index for 500 × 384-dim vectors ≈ 0.75 MB (float32) — trivial
- **Dependencies**: `faiss-cpu` is a single pip install; ChromaDB brings additional dependencies (onnxruntime, etc.)
- **Persistence**: Not needed for MVP — embeddings regenerated on each clustering run from classified feedback (deterministic). FAISS index rebuilt each run.
- **Constitution Alignment**: Principle I (Fixed Stack) — "FAISS or ChromaDB embedded only"; FAISS is lighter weight

### Alternatives Considered:
| Option | Pros | Cons | Verdict |
|--------|------|------|---------|
| **ChromaDB** | Persistent, metadata filtering, HTTP API option | Heavier deps, overkill for 500 records, extra complexity | Rejected |
| **scikit-learn NearestNeighbors** | No extra dep, brute-force/ball-tree/kdtree | Slower for high-dim; no GPU; less optimized | Rejected |
| **FAISS** | Fast, battle-tested, minimal API, CPU/GPU | No built-in persistence (handled by rebuild) | **Selected** |

---

## 2. Clustering Algorithm Choice

### Decision: Threshold-based Graph Clustering (Connected Components on Similarity Graph)

### Rationale:
- **PRD Requirement**: "Configurable similarity threshold" (§438) — directly maps to edge threshold in similarity graph
- **Deterministic**: Same embeddings + same threshold = same clusters (reproducibility)
- **Interpretable**: Cluster = connected component where all pairs ≥ threshold (transitive closure via representatives)
- **Configurable**: Threshold, min_cluster_size, max_clusters all map naturally
- **No hyperparameter tuning**: Unlike HDBSCAN (min_cluster_size, min_samples, cluster_selection_epsilon)

### Algorithm:
1. Compute all-pairs cosine similarity (or FAISS k-NN for efficiency)
2. Build graph: nodes = feedback records, edges = similarity ≥ threshold
3. Find connected components = initial clusters
4. Filter components < min_cluster_size → unclustered
5. If components > max_clusters: merge smallest/lowest-confidence until ≤ max_clusters
6. For each cluster: select representative (centroid = mean embedding; closest record to centroid)
7. Compute cluster confidence = mean intra-cluster similarity

### Alternatives Considered:
| Algorithm | Pros | Cons | Verdict |
|-----------|------|------|---------|
| **HDBSCAN** | Handles variable density, noise points | Multiple hyperparams; non-deterministic w/o fixed seed; threshold not direct | Rejected |
| **Agglomerative (sklearn)** | Hierarchical, configurable linkage | Requires n_clusters or distance_threshold; less direct mapping to "similarity ≥ X" | Rejected |
| **K-Means** | Fast, simple | Requires k; spherical clusters; doesn't respect similarity threshold | Rejected |
| **Graph Connected Components** | Direct threshold mapping, deterministic, interpretable | O(n²) similarity (mitigated by FAISS k-NN) | **Selected** |

### Optimization:
- Use FAISS `IndexFlatIP` (inner product = cosine for normalized vectors) for k-NN search
- For each record, find k=50 nearest neighbors (covers max_clusters=50)
- Build graph from k-NN edges only (sparse) instead of all-pairs
- Complexity: O(n log n) for index build + O(n·k) for search

---

## 3. LLM-Based Cluster Naming

### Decision: Single LLM Call per Cluster with Structured Output

### Prompt Design:
- **Input**: 3-5 representative feedback texts (verbatim)
- **Output**: JSON with `problem_title` (≤80 chars) and `problem_description` (≤300 chars)
- **Constraints**: Grounded in feedback only; no invented features/segments; SaaS analytical lens from vibe

### Implementation:
- Reuse existing `classification/service.py` pattern: `LLMProvider` + strict JSON parsing + Pydantic validation
- New prompt template in `clustering/naming.py`
- Batch naming: process clusters sequentially (LLM calls are fast for short texts)
- Fallback: if LLM fails, use heuristic (most common classification category + "issues")

### Rationale:
- PRD §424-425: "Problem title" and "Problem description" required per cluster
- Constitution Principle III: Extend existing LLM infrastructure (OllamaProvider, FakeProvider, prompting patterns)
- Evidence traceability: prompt includes only representative feedback (no external context)

---

## 4. Embedding Batch Size Optimization

### Decision: Batch Size = 32 (Configurable via Vibe)

### Rationale:
- `sentence-transformers` default batch size is 32
- M1/M2 Mac unified memory: 32 × 384-dim ≈ negligible VRAM/RAM
- Larger batches (64, 128) show diminishing returns for small datasets (500 records)
- Configurable via `vibe.clustering.batch_size` (default 32) for future tuning

### Performance Estimate:
- `all-MiniLM-L6-v2`: ~1000 texts/sec on M1 CPU
- 500 records × 2 passes (encode + maybe re-encode) ≈ <1 second actual compute
- With Python overhead, progress updates: ~5-10 seconds total

---

## 5. Incremental Clustering Strategy

### Decision: Full Re-run Only for MVP; Incremental Assignment as P1 Enhancement

### Rationale:
- **MVP Scope (7 days)**: Full re-cluster on demand is simpler, deterministic, matches PRD "re-running clustering" (FR-016)
- **Data Volume**: 500 records → <60 seconds (SC-001); re-run cost is acceptable
- **Complexity**: Incremental requires:
  - Tracking which feedback already clustered
  - Embedding new records only
  - Assigning to existing clusters (similarity search against centroids)
  - Handling cluster drift (centroids shift) — requires periodic full re-run anyway
- **P1 Roadmap**: "Emerging problem detection" (PRD §18, Phase 3) implies incremental later

### MVP Behavior:
- "Run Clustering" button → archives existing active clusters (status='archived') → full re-cluster
- User can adjust threshold in vibe config → re-run
- New feedback imported → shows as "unclustered" until next run

---

## 6. Embedding Storage Decision

### Decision: Regenerate on Each Run (No Persistent Storage for MVP)

### Rationale:
- **Deterministic**: Same model + same text = same embedding (within float precision)
- **Simplicity**: No .npy files, no BLOB columns, no FAISS index persistence
- **Storage**: 500 × 384 × 4 bytes = 768 KB — trivial to regenerate
- **Constitution**: Principle III (Extend Don't Rewrite) — avoids new storage infrastructure
- **Traceability**: Embeddings derived from `feedback.feedback_text` which is immutable

### Future (P2):
- Persist embeddings to avoid re-computation
- FAISS index persistence for faster incremental updates

---

## Summary of Decisions

| Topic | Decision | Key Reason |
|-------|----------|------------|
| Vector Search | FAISS (faiss-cpu) | Fast, lightweight, embedded, no service |
| Clustering Algorithm | Graph Connected Components (threshold-based) | Direct PRD mapping, deterministic, interpretable |
| Cluster Naming | LLM per cluster (structured JSON) | Reuses existing LLM infrastructure |
| Batch Size | 32 (configurable) | sentence-transformers default, fast enough |
| Incremental | Full re-run only (MVP) | Simpler, <60s, matches FR-016 |
| Embedding Storage | Regenerate each run | Deterministic, no new infrastructure |

---

## Next Steps

Proceed to Phase 1: Create `data-model.md`, `contracts/`, and `quickstart.md`.