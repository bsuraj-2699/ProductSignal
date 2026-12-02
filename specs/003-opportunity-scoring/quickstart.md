# Quickstart: Opportunity Scoring Validation

**Feature**: Opportunity Scoring (specs/003-opportunity-scoring/)  
**Purpose**: Runnable validation scenarios proving the feature works end-to-end

---

## Prerequisites

1. **ProductSignal running locally**:
   ```bash
   cd /Users/bsuraj/ProductSignal
   source .venv/bin/activate
   pip install -e .
   ```

2. **Ollama running with Qwen model** (for LLM rationale):
   ```bash
   ollama serve &
   ollama pull qwen2.5:7b
   ```

3. **Complete pipeline up to clustering**:
   - Run Product Context setup (Home page) → create SaaS product
   - Run Feedback Ingestion (page 2) → import Kaggle dataset
   - Run AI Classification (page 3) → classify feedback
   - Run Problem Clustering (page 4) → create clusters

---

## Validation Scenarios

### Scenario 1: Full Scoring Pipeline (Happy Path)

**Goal**: Verify clusters → scoring → opportunities → UI works end-to-end

**Steps**:

1. **Start Streamlit app**:
   ```bash
   streamlit run src/productsignal/app/Home.py
   ```

2. **Navigate to Opportunity Scoring page** (will be page 5):
   - URL: `http://localhost:8501/Opportunity_Scoring`

3. **Verify page loads with active product context**:
   - Sidebar shows active product name and vibe
   - "Run Scoring" button is enabled

4. **Run scoring**:
   - Click "Run Scoring"
   - Observe progress: "Fetching clusters..." → "Scoring clusters..." → "Saving opportunities..."
   - Completion message: "Scoring complete: N opportunities created"

5. **Verify opportunities in UI**:
   - Opportunity list shows: Problem Title (from cluster), Score, Frequency, Severity, Segment Impact, Recency, Business Relevance, Status
   - Opportunities sorted by score descending (highest first)
   - Each opportunity clickable for detail view

6. **Verify opportunity detail**:
   - Click an opportunity → shows dimension breakdown
   - For each dimension: Score (1-5), Weight, Weighted Contribution, Reasoning, Evidence Refs
   - Shows Missing Information flags if any
   - Shows LLM Rationale and Confidence
   - Shows Scoring Weights Used

7. **Verify evidence traceability**:
   - Click "View Evidence" → shows direct quotes, aggregated statistics, pattern observations
   - Each evidence links back to source feedback/cluster

**Expected Outcomes**:
- ✅ Opportunities created (N > 0 if clusters exist)
- ✅ All scores in 20-100 range
- ✅ Scores sorted descending
- ✅ Dimension breakdown shows all 5 dimensions with scores 1-5
- ✅ Weights match vibe config (25%, 25%, 20%, 10%, 20%)
- ✅ Missing information flags appear where data unavailable
- ✅ Total time < 5 seconds for 50 clusters (SC-001)

---

### Scenario 2: Weight Configuration Changes

**Goal**: Verify configurable weights affect rankings

**Steps**:

1. **Run scoring with default weights** (Frequency 25%, Severity 25%, Segment 20%, Recency 10%, Business 20%)
   - Note top 3 opportunities and their scores

2. **Modify vibe config**:
   - Edit `config/vibes/saas.yaml`:
     ```yaml
     scoring_weights:
       frequency: 0.40
       severity: 0.10
       segment_impact: 0.20
       recency: 0.10
       business_relevance: 0.20
     ```

3. **Restart Streamlit app** (config loaded at startup)

4. **Re-run scoring**

5. **Verify ranking changes**:
   - Opportunities with high frequency should rank higher
   - Opportunities with high severity but low frequency should rank lower
   - Weight display in UI shows new values

**Expected Outcomes**:
- ✅ Rankings change based on new weights
- ✅ UI displays updated weights
- ✅ No errors during re-scoring

---

### Scenario 3: Missing Data Handling

**Goal**: Verify missing data is flagged appropriately

**Steps**:

1. **Create a cluster with incomplete metadata** (e.g., no segment_distribution, no dates):
   - Directly in DB or via test script

2. **Run scoring**

3. **Inspect opportunity detail**:
   - Segment Impact dimension shows "Insufficient Data" flag
   - Recency dimension shows "Observation dates unavailable" flag
   - Missing information list in opportunity detail includes flags

**Expected Outcomes**:
- ✅ Dimensions with missing data show score=1 (conservative default)
- ✅ Missing information flags displayed in UI
- ✅ Scoring rationale explains missing data
- ✅ Final score reflects conservative defaults

---

### Scenario 4: Re-run Scoring (Idempotency)

**Goal**: Verify re-scoring produces identical results and archives previous

**Steps**:

1. **Run scoring** → note opportunity IDs and scores

2. **Re-run scoring** (without changing clusters)

3. **Verify**:
   - Previous opportunities archived (status='archived')
   - New opportunities have same scores (deterministic)
   - Same number of opportunities created

**Expected Outcomes**:
- ✅ Deterministic scores (SC-002, SC-008)
- ✅ Previous opportunities archived, not deleted
- ✅ No duplicate active opportunities

---

### Scenario 5: Opportunity Review Workflow

**Goal**: Verify review/approve/reject workflow

**Steps**:

1. **Open opportunity detail**

2. **Click "Review"** → status changes to "reviewed"

4. **Click "Approve"** → status changes to "approved"

5. **Click "Reject"** → status changes to "rejected"

6. **Verify**:
   - Status updates in list view
   - Only "identified" and "reviewed" can be approved
   - "archived" opportunities don't appear in active list

**Expected Outcomes**:
- ✅ Status transitions work
- ✅ Only approved opportunities proceed to brief generation
- ✅ Archived opportunities hidden from active list

---

### Scenario 6: LLM Rationale (with Ollama)

**Goal**: Verify LLM generates rationale when available

**Prerequisites**: Ollama running with qwen2.5:7b

**Steps**:

1. **Run scoring** with Ollama running

2. **Inspect opportunity detail**:
   - Scoring rationale shows LLM-generated explanation
   - LLM confidence displayed
   - Each dimension has LLM reasoning + evidence refs

**Expected Outcomes**:
- ✅ LLM rationale displayed when Ollama available
- ✅ Fallback to rule-based rationale when Ollama unavailable
- ✅ Confidence score displayed

---

### Scenario 7: Performance Benchmark

**Goal**: Validate SC-001 (50 clusters < 5 seconds)

**Steps**:

1. **Ensure 50+ clusters exist** (run clustering on full dataset)

2. **Run scoring** with timer

3. **Record duration** from completion message

**Expected Outcomes**:
- ✅ Total time < 5 seconds
- ✅ Progress bar updates smoothly
- ✅ No timeouts or errors

---

## Test Commands (Headless)

### Unit Tests
```bash
# Run all prioritization unit tests
pytest tests/unit/prioritization/ -v

# Run specific test
pytest tests/unit/prioritization/test_dimensions.py::test_frequency_calculator -v
pytest tests/unit/prioritization/test_engine.py::test_scoring_deterministic -v
pytest tests/unit/prioritization/test_repository.py -v
pytest tests/unit/prioritization/test_service.py -v
```

### Integration Test
```bash
# Full pipeline test (requires Ollama)
pytest tests/integration/prioritization/test_prioritization_pipeline.py -v
```

### Fake Provider Test (No Ollama)
```bash
# Uses FakeProvider, FakeLLMScoreAdvisor, etc.
pytest tests/unit/prioritization/ -k "fake" -v
```

---

## Expected Test Coverage

| Component | Unit Tests | Integration Tests |
|-----------|------------|-------------------|
| Dimensions (5 calculators) | ✅ Fake + real | ✅ |
| LLM Score Advisor | ✅ Fake + real LLM | ✅ |
| Prioritization Engine | ✅ Fake components | ✅ Full pipeline |
| Repository | ✅ Fake + real SQLite | ✅ |
| Service | ✅ Fake components | ✅ Full pipeline |
| UI Page | ❌ (manual) | ✅ Streamlit AppTest |

---

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError: productsignal` | Package not installed | `pip install -e .` |
| `Ollama connection refused` | Ollama not running | `ollama serve` |
| `Model not found` | Qwen not pulled | `ollama pull qwen2.5:7b` |
| Scoring takes >5s | Too many clusters, slow LLM | Check cluster count, reduce LLM calls |
| Zero opportunities | No active clusters | Run clustering first |
| Scores all identical | All clusters have same metadata | Check cluster differentiation |
| Weight config not applied | Config cached | Restart Streamlit after config change |

---

## Definition of Done (Validation Checklist)

- [ ] Scenario 1: Full pipeline works end-to-end
- [ ] Scenario 2: Weight changes affect rankings
- [ ] Scenario 3: Missing data flagged correctly
- [ ] Scenario 4: Re-run is deterministic and archives previous
- [ ] Scenario 5: Review workflow works
- [ ] Scenario 6: LLM rationale works (when Ollama available)
- [ ] Scenario 7: Performance < 5s for 50 clusters
- [ ] Unit tests pass (`pytest tests/unit/prioritization/ -v`)
- [ ] Integration test passes (`pytest tests/integration/prioritization/ -v`)
- [ ] All 442 existing tests still pass
- [ ] UI shows opportunities with correct scores and breakdowns
- [ ] Evidence traceability works (click through to source)
- [ ] Missing information flags display correctly
- [ ] Weight config changes reflected in UI after restart