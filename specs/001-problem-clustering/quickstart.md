# Quickstart: Problem Clustering Validation

**Feature**: Problem Clustering (specs/001-problem-clustering/)  
**Purpose**: Runnable validation scenarios proving the feature works end-to-end

---

## Prerequisites

1. **ProductSignal running locally**:
   ```bash
   cd /Users/bsuraj/ProductSignal
   source .venv/bin/activate
   pip install -e .  # or pip install -r requirements.txt
   pip install faiss-cpu  # Required for clustering
   ```

2. **Ollama running with Qwen model**:
   ```bash
   ollama serve &
   ollama pull qwen2.5:7b
   ```

3. **Active product with classified feedback**:
   - Run Product Context setup (Home page) → create SaaS product
   - Run Feedback Ingestion (page 2) → import Kaggle dataset
   - Run Classification (not yet built, but can use fake provider for testing)

---

## Validation Scenarios

### Scenario 1: Full Clustering Pipeline (Happy Path)

**Goal**: Verify embeddings → clustering → naming → persistence works end-to-end

**Steps**:

1. **Start Streamlit app**:
   ```bash
   streamlit run src/productsignal/app/Home.py
   ```

2. **Navigate to Problem Clustering page** (will be page 3):
   - URL: `http://localhost:8501/Problem_Clustering`

3. **Verify page loads with active product context**:
   - Sidebar shows active product name and vibe
   - "Run Clustering" button is enabled

4. **Run clustering**:
   - Click "Run Clustering"
   - Observe progress: "Generating embeddings..." → "Clustering feedback..." → "Naming clusters..."
   - Completion message: "Clustering complete: N clusters created"

5. **Verify clusters in UI**:
   - Cluster list shows: Problem Title, Feedback Count, Confidence, Status
   - Each cluster clickable for detail view

6. **Verify cluster detail**:
   - Click a cluster → shows member feedback with original text
   - Representative comments marked with badge
   - Source distribution, segment distribution, dates shown

**Expected Outcomes**:
- ✅ Clusters created (>0 if feedback similar enough)
- ✅ Each cluster has title, description, count, confidence
- ✅ Member feedback accessible with original text
- ✅ Total time < 60 seconds (SC-001)
- ✅ Cluster confidence ≥ 0.75 for ≥80% of clustered feedback (SC-002)

---

### Scenario 2: Threshold Sensitivity

**Goal**: Verify configurable similarity threshold changes cluster granularity

**Steps**:

1. **Run clustering with default threshold (0.75)**:
   - Note number of clusters created (e.g., 12)

2. **Change threshold in vibe config**:
   - Edit `config/vibes/saas.yaml`:
     ```yaml
     clustering:
       similarity_threshold: 0.85  # Was 0.75
     ```

3. **Re-run clustering**:
   - Click "Run Clustering" again (archives previous)

4. **Verify fewer clusters**:
   - Cluster count should decrease (e.g., 12 → 8)
   - Cluster confidence should increase

**Expected Outcomes**:
- ✅ Higher threshold → fewer, tighter clusters (SC-006)
- ✅ Lower threshold → more, broader clusters

---

### Scenario 3: Manual Cluster Correction (Merge)

**Goal**: Verify merge operation persists and updates metadata

**Steps**:

1. **Identify two related clusters** (e.g., "Dashboard Load" and "Report Performance")

2. **Merge clusters**:
   - Select both clusters (checkboxes)
   - Click "Merge Selected"
   - Confirm in dialog

3. **Verify result**:
   - Source cluster status = "merged"
   - Target cluster feedback_count = sum of both
   - Target cluster source_distribution combined
   - Target cluster dates span both originals

**Expected Outcomes**:
- ✅ Merge completes in <2 seconds (SC-005)
- ✅ Metadata correctly recomputed
- ✅ Source cluster archived as "merged"

---

### Scenario 4: Manual Cluster Correction (Split)

**Goal**: Verify split operation creates new cluster with subset

**Steps**:

1. **Open a cluster with mixed feedback** (e.g., 15 records)

2. **Split cluster**:
   - Select 5 feedback records (checkboxes in detail view)
   - Click "Split Selection"
   - Enter new title: "Mobile App Crashes"
   - Enter description: "Crashes on iOS/Android during sync"
   - Confirm

3. **Verify result**:
   - New cluster created with selected feedback
   - Original cluster feedback_count reduced by 5
   - Original cluster status = "split"
   - New cluster has correct metadata

**Expected Outcomes**:
- ✅ Split completes in <2 seconds (SC-005)
- ✅ Both clusters have correct counts and metadata
- ✅ New cluster status = "active"

---

### Scenario 5: Manual Cluster Correction (Move Feedback)

**Goal**: Verify individual feedback reassignment

**Steps**:

1. **Open cluster detail view**

2. **Move feedback**:
   - Select 1 feedback record
   - Click "Move to Cluster"
   - Select target cluster from dropdown
   - Confirm

3. **Verify result**:
   - Source cluster count -1
   - Target cluster count +1
   - Feedback appears in target cluster detail
   - Feedback no longer in source cluster detail

**Expected Outcomes**:
- ✅ Move completes in <2 seconds (SC-005)
- ✅ Both clusters metadata updated

---

### Scenario 6: Re-run Clustering (Archive Behavior)

**Goal**: Verify re-running archives previous clusters

**Steps**:

1. **Run clustering** → note cluster IDs (e.g., 1, 2, 3)

2. **Change threshold** (e.g., 0.75 → 0.80)

3. **Run clustering again**

4. **Verify**:
   - Previous clusters (1, 2, 3) status = "archived"
   - New clusters have new IDs (4, 5, 6...)
   - UI shows only active clusters by default

**Expected Outcomes**:
- ✅ Old clusters archived, not deleted
- ✅ New clustering independent of previous

---

### Scenario 7: Edge Case - No Clusters Formed

**Goal**: Verify handling when threshold too high

**Steps**:

1. **Set threshold to 0.99** in vibe config

2. **Run clustering**

3. **Verify**:
   - "No clusters formed" message
   - Zero clusters created
   - All feedback unclustered
   - UI shows empty state with guidance

**Expected Outcomes**:
- ✅ Graceful handling, no errors
- ✅ User informed why no clusters

---

### Scenario 8: Performance Benchmark

**Goal**: Validate SC-001 (500 records < 60 seconds)

**Steps**:

1. **Ensure 500+ classified feedback records** (import full Kaggle dataset)

2. **Run clustering** with timer

3. **Record duration** from completion message

**Expected Outcomes**:
- ✅ Total time < 60 seconds on M1/M2 Mac
- ✅ Embedding generation < 30 seconds
- ✅ Clustering + naming < 30 seconds

---

## Test Commands (Headless)

### Unit Tests
```bash
# Run all clustering unit tests
pytest tests/unit/test_embeddings.py tests/unit/test_similarity.py tests/unit/test_algorithm.py tests/unit/test_repository.py tests/unit/test_naming.py tests/unit/test_service.py -v

# Run specific test
pytest tests/unit/test_algorithm.py::test_threshold_clustering -v
```

### Integration Test
```bash
# Full pipeline test (requires Ollama)
pytest tests/integration/test_clustering_pipeline.py -v
```

### Fake Provider Test (No Ollama)
```bash
# Uses FakeProvider, FakeEmbeddingProvider, etc.
pytest tests/unit/ -k "fake" -v
```

---

## Expected Test Coverage

| Component | Unit Tests | Integration Tests |
|-----------|------------|-------------------|
| Embeddings | ✅ Fake + real model | ✅ |
| Similarity (FAISS) | ✅ Fake + real index | ✅ |
| Algorithm | ✅ Deterministic fake | ✅ |
| Repository | ✅ Fake + real SQLite | ✅ |
| Naming | ✅ Fake + real LLM | ✅ |
| Service | ✅ Fake components | ✅ Full pipeline |

---

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError: faiss` | faiss-cpu not installed | `pip install faiss-cpu` |
| `Ollama connection refused` | Ollama not running | `ollama serve` |
| `Model not found` | Qwen not pulled | `ollama pull qwen2.5:7b` |
| Clustering takes >60s | Large dataset, no batching | Check batch_size=32 in vibe config |
| Zero clusters | Threshold too high | Lower threshold in saas.yaml |
| UI not updating | Streamlit cache | Add `st.rerun()` after actions |

---

## Definition of Done (Validation Checklist)

- [ ] Scenario 1: Full pipeline works end-to-end
- [ ] Scenario 2: Threshold sensitivity verified
- [ ] Scenario 3: Merge works with metadata recomputation
- [ ] Scenario 4: Split works with metadata recomputation
- [ ] Scenario 5: Move feedback works
- [ ] Scenario 6: Re-run archives previous clusters
- [ ] Scenario 7: High threshold handled gracefully
- [ ] Scenario 8: Performance < 60s for 500 records
- [ ] Unit tests pass (fake providers)
- [ ] Integration test passes (real Ollama + FAISS)
- [ ] UI shows clusters with correct data
- [ ] Manual corrections persist across page reloads