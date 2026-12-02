# Quickstart: Grok Cloud Provider Validation

**Feature**: Grok Cloud Provider Configuration (specs/004-grok-cloud-provider/)  
**Purpose**: Runnable validation scenarios proving the feature works end-to-end

---

## Prerequisites

1. **Grok Cloud API Access**:
   - Sign up at https://x.ai/api
   - Get API key from dashboard
   - Ensure access to desired model (gpt-4o, grok-3, etc.)

2. **ProductSignal Running Locally**:
   ```bash
   cd /Users/bsuraj/ProductSignal
   source .venv/bin/activate
   pip install -e .
   ```

3. **Complete Pipeline Up to Classification**:
   - Run Product Context setup (Home page) → create SaaS product
   - Run Feedback Ingestion (page 2) → import Kaggle dataset
   - Run AI Classification (page 3) → will use new Grok Cloud provider

---

## Validation Scenarios

### Scenario 1: Basic Configuration & Classification (Happy Path)

**Goal**: Verify Grok Cloud provider works with valid API key

**Steps**:

1. **Set API Key**:
   ```bash
   export GROK_API_KEY="your-actual-api-key-here"
   ```

2. **Update saas.yaml** (already done in implementation):
   ```yaml
   provider:
     name: "grok"
     model: "gpt-4o"
     base_url: "https://api.x.ai/v1"
     timeout_seconds: 30.0
     api_key_env: "GROK_API_KEY"
   ```

3. **Start Streamlit App**:
   ```bash
   streamlit run src/productsignal/app/Home.py
   ```

4. **Run Full Pipeline**:
   - Home page → Create/select SaaS product
   - Page 2 (Feedback Ingestion) → Import Kaggle dataset
   - Page 3 (AI Classification) → Run classification
   - Page 4 (Problem Clustering) → Run clustering
   - Page 5 (Opportunity Scoring) → Run scoring

5. **Verify Classification Works**:
   - Check that classification completes without errors
   - Verify classifications stored in database with valid categories
   - Check classification output format matches schema

**Expected Outcomes**:
- ✅ Classification completes without connection errors
- ✅ Classifications stored in `classifications` table
- ✅ Output format matches existing schema (primary_category, sentiment, severity, etc.)
- ✅ API calls go to `https://api.x.ai/v1` (check logs)

---

### Scenario 2: Missing API Key Handling

**Goal**: Verify clear error when GROK_API_KEY is missing

**Steps**:

1. **Unset API Key**:
   ```bash
   unset GROK_API_KEY
   ```

2. **Run Classification**:
   - Go to AI Classification page (page 3)
   - Click "Run Classification"

3. **Verify Error Handling**:
   - Should see clear error message: "GROK_API_KEY environment variable not set"
   - Should NOT crash with obscure error
   - Should provide guidance on how to set the key

**Expected Outcomes**:
- ✅ Clear, actionable error message
- ✅ No stack trace or cryptic error
- ✅ Instructions for fixing the issue

---

### Scenario 3: Invalid API Key Handling

**Goal**: Verify authentication error handling

**Steps**:

1. **Set Invalid API Key**:
   ```bash
   export GROK_API_KEY="invalid-key-12345"
   ```

2. **Run Classification**

3. **Verify Error Handling**:
   - Should see authentication error (401 Unauthorized)
   - Error message should indicate invalid API key
   - Should not crash or hang indefinitely

**Expected Outcomes**:
- ✅ Clear authentication error message
- ✅ No crash or hang
- ✅ Helpful error message for debugging

---

### Scenario 4: Rate Limit Handling

**Goal**: Verify retry logic on rate limits

**Steps**:

1. **Set Valid API Key**
2. **Run Multiple Classifications Rapidly** (or simulate rate limit):
   - Run classification on large dataset
   - Or temporarily lower rate limit in test

3. **Verify Retry Logic**:
   - Should retry up to 3 times (from saas.yaml `max_retries: 3`)
   - Should use exponential backoff (1s, 2s, 4s)
   - Should respect `Retry-After` header if present
   - Should eventually succeed or fail gracefully

**Expected Outcomes**:
- ✅ Automatic retries on 429 status
- ✅ Exponential backoff between retries
- ✅ Respects `Retry-After` header
- ✅ Max 3 retries then graceful failure

---

### Scenario 5: Model Configuration

**Goal**: Verify different models work

**Steps**:

1. **Test with gpt-4o** (default):
   ```yaml
   provider:
     model: "gpt-4o"
   ```

2. **Test with grok-3** (if available):
   ```yaml
   provider:
     model: "grok-3"
   ```

3. **Verify Both Work**:
   - Classification succeeds with both models
   - Output format consistent
   - Response times reasonable

**Expected Outcomes**:
- ✅ Both models work (if available)
- ✅ Consistent output format
- ✅ Model name reflected in response metadata

---

### Scenario 6: Timeout Handling

**Goal**: Verify timeout configuration works

**Steps**:

1. **Set Short Timeout**:
   ```yaml
   provider:
     timeout_seconds: 5.0
   ```

2. **Run Classification on Large Input** (or simulate slow response)

3. **Verify Timeout**:
   - Should timeout after ~5 seconds
   - Should retry up to 3 times (max_retries)
   - Should show timeout error, not hang indefinitely

**Expected Outcomes**:
- ✅ Timeout respected
- ✅ Retries attempted
- ✅ Clear timeout error message

---

## Test Commands (Headless)

### Unit Tests
```bash
# Run all Grok provider unit tests
pytest tests/unit/llm/test_grok_provider.py -v

# Run specific test
pytest tests/unit/llm/test_grok_provider.py::test_grok_provider_initialization -v
```

### Integration Test
```bash
# Full pipeline test (requires Ollama/Grok Cloud)
pytest tests/integration/test_grok_classification_pipeline.py -v
```

### Fake Provider Test (No API Required)
```bash
# Uses FakeProvider, FakeGrokProvider
pytest tests/unit/llm/ -k "grok" -v
```

---

## Expected Test Coverage

| Component | Unit Tests | Integration Tests |
|-----------|------------|-------------------|
| GrokCloudProvider init | ✅ Valid/invalid config | ✅ |
| GrokCloudProvider.generate | ✅ Fake + real API | ✅ Full pipeline |
| Config validation | ✅ Valid/invalid YAML | ✅ |
| Missing API key | ✅ Clear error | ✅ |
| Invalid API key | ✅ Auth error | ✅ |
| Rate limiting | ✅ Retry logic | ✅ |
| Timeout handling | ✅ Timeout + retry | ✅ |

---

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| `GROK_API_KEY not set` | Env var not exported | `export GROK_API_KEY="..."` |
| `Connection refused` | Wrong base_url | Check `base_url: https://api.x.ai/v1` |
| `401 Unauthorized` | Invalid API key | Check API key in xAI dashboard |
| `429 Rate Limited` | Too many requests | Wait, or increase retry delay |
| `Timeout` | Slow response | Increase `timeout_seconds` |
| `Model not found` | Model name typo | Check model name in xAI docs |

---

## Definition of Done (Validation Checklist)

- [ ] saas.yaml updated with Grok Cloud provider config
- [ ] GROK_API_KEY environment variable set
- [ ] Classification runs successfully with Grok Cloud
- [ ] Output format matches existing schema
- [ ] Missing API key shows clear error
- [ ] Invalid API key shows auth error
- [ ] Rate limiting triggers retries
- [ ] Timeout triggers retries then fails gracefully
- [ ] All 442 existing tests still pass
- [ ] New unit tests for Grok provider pass
- [ ] Integration test passes (with valid API key)