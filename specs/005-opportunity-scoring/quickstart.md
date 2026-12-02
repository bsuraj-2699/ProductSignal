# Quickstart: Opportunity Scoring Validation

**Feature**: Opportunity Scoring (specs/005-opportunity-scoring/)  
**Purpose**: Runnable validation scenarios proving the feature works end-to-end

---

## Prerequisites

1. **ProductSignal running locally**:
   ```bash
   cd /Users/bsuraj/ProductSignal
   source .venv/bin/activate
   pip install -e .
   pip install faiss-cpu  # Required for clustering (already in pyproject.toml)
   ```

2. **Grok Cloud API Access** (for LLM rationale):
   - Set `GROK_API_KEY` environment variable
   - Or use FakeProvider for testing without API calls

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
   - Opportunity list shows: Problem Title, Score, Frequency, Severity, Segment Impact, Recency, Business Relevance, Status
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
- ✅ Scores sorted descending (highest first)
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
   - Weight display in UI shows updated values

**Expected Outcomes**:
- ✅ Rankings change based on new weights
- ✅ UI displays updated weights
- ✅ No errors during re-scoring

---

### Scenario 3: Missing Data Handling

**Goal**: Verify missing data is flagged appropriately

**Steps**:

1. **Create a cluster with incomplete metadata** (via test script or direct DB insert):
   - Missing `segment_distribution`
   - Missing `last_observed_at`
   - Missing `related_product_areas`

2. **Run scoring**

3. **Inspect opportunity detail**:
   - Segment Impact shows "Insufficient Data" flag
   - Recency shows "Observation dates unavailable" flag
   - Business Relevance shows "Product area data unavailable" flag
   - Missing information list in opportunity detail includes all flags

**Expected Outcomes**:
- ✅ Dimensions with missing data show score=1 (conservative default)
- ✅ Missing information flags displayed in UI
- ✅ Scoring rationale explains missing data
- ✅ Final score reflects conservative defaults

---

### Scenario 4: Re-run Scoring (Idempotency)

**Goal**: Verify re-running scoring produces identical results and archives previous

**Steps**:

1. **Run scoring** → note opportunity IDs and scores

2. **Re-run scoring** (without changing clusters)

3. **Verify**:
   - Previous opportunities archived (status='archived')
   - New opportunities have same scores (deterministic)
   - Same number of opportunities created
   - No duplicate active opportunities

**Expected Outcomes**:
- ✅ Deterministic scores (SC-002, SC-008)
- ✅ Previous opportunities archived (status='archived')
- ✅ No duplicate active opportunities

---

### Scenario 5: Weight Configuration Changes

**Goal**: Verify weight config changes are validated and affect rankings

**Steps**:

1. **Edit `config/vibes/saas.yaml`**:
   ```yaml
   scoring_weights:
     frequency: 0.40
     severity: 0.10
     segment_impact: 0.20
     recency: 0.10
     business_relevance: 0.20
   ```

2. **Restart Streamlit**

3. **Re-run scoring**

4. **Verify**:
   - New weights displayed in UI
   - Rankings change (high-frequency clusters rank higher)
   - Weights sum to 1.0 validation works

**Expected Outcomes**:
- ✅ Config change reflected without code changes
- ✅ Invalid weights (sum ≠ 1.0) rejected at config load

---

### Scenario 6: Missing API Key Handling

**Goal**: Verify graceful handling of missing GROK_API_KEY

**Steps**:

1. **Unset API key**:
   ```bash
   unset GROK_API_KEY
   ```

2. **Run classification** (page 3) or **scoring** (page 5)

3. **Verify**:
   - Clear error message: "GROK_API_KEY environment variable not set"
   - No crash or stack trace
   - Guidance to set the key

**Expected Outcomes**:
- ✅ Clear, actionable error message
- ✅ No stack trace exposed to user
- ✅ Graceful degradation (rule-based only if implemented)

---

### Scenario 7: Performance Benchmark

**Goal**: Validate SC-001 (<5s for 50 clusters)

**Steps**:

1. **Ensure 50+ clusters exist** (run clustering on full dataset)

2. **Run scoring** with timer

3. **Verify**:
   - Completion time < 5 seconds
   - Progress updates at reasonable intervals
   - No UI freezing

**Expected Outcomes**:
- ✅ Total time < 5 seconds (SC-001)
- ✅ Progress updates visible
- ✅ No UI freezing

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

### Fake Provider Test (No Ollama/Grok Cloud)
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

## Expected Test Coverage

| Component | Target Coverage |
|-----------|-----------------|
| Dimensions (5 calculators) | 90%+ |
| LLM Score Advisor | 85%+ |
| Prioritization Engine | 85%+ |
| Repository | 90%+ |
| Service | 85%+ |
| Overall | 85%+ |

---

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| `GROK_API_KEY not set` | Env var not exported | `export GROK_API_KEY="..."` |
| `ModuleNotFoundError: productsignal` | Package not installed | `pip install -e .` |
| `ModuleNotFoundError: faiss` | FAISS not installed | `pip install faiss-cpu` |
| Clustering returns 0 clusters | Threshold too high | Lower `similarity_threshold` in saas.yaml |
| Scoring takes >5s | Too many clusters | Check `max_clusters` in saas.yaml |
| Weights don't sum to 1.0 | Config validation error | Check `scoring_weights` in saas.yaml |
| LLM returns invalid JSON | Model output format | Check prompt template, reduce temperature |

---

## Definition of Done (Validation Checklist)

- [ ] Scenario 1: Full pipeline works end-to-end
- [ ] Scenario 2: Weight changes affect rankings
- [ ] Scenario 3: Missing data flagged correctly
- [ ] Scenario 4: Re-run is deterministic and archives previous
- [ ] Scenario 5: Weight config changes reflected
- [ ] Scenario 6: Missing API key handled gracefully
- [ ] Scenario 7: Performance < 5s for 50 clusters
- [ ] Unit tests pass (`pytest tests/unit/prioritization/ -v`)
- [ ] Integration test passes (`pytest tests/integration/prioritization/ -v`)
- [ ] All 477 existing tests still pass
- [ ] UI shows opportunities with correct scores and breakdowns
- [ ] Weight config changes reflected after restart
- [ ] Missing data flagged in UI
- [ ] Re-run scoring archives previous and produces identical scores

---

## Next Steps After Validation

1. **Update STATUS.md** with Opportunity Scoring implementation status (Done/Partial)
2. **Run `/speckit.tasks`** to generate implementation tasks
3. **Begin implementation** starting with Phase 2 (Foundational) tasks:
   - T003: Create `src/productsignal/prioritization/` package structure
   - T004: Create `models.py` with Pydantic models
   - T005-T009: Implement dimension calculators, engine, repository, service
   - T010-T016: Implement Streamlit page
   - T017-T028: Polish and validation