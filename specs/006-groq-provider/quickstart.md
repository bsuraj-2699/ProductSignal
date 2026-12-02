# Quickstart: Groq Provider Validation Guide

**Feature**: Groq Provider Implementation  
**Date**: 2026-11-28  
**Status**: Draft

---

## Prerequisites

### 1. Get Groq API Key
1. Go to https://console.groq.com/
2. Sign up / log in
3. Navigate to API Keys
4. Create new API key
5. Copy the key (starts with `gsk_`)

### 2. Configure Environment
Create or update `.env` in project root:
```bash
GROQ_API_KEY=your-gsk-key-here
```

### 3. Update saas.yaml
Edit `config/vibes/saas.yaml` provider section:
```yaml
provider:
  name: "groq"
  model: "gpt-oss-120b"
  base_url: "https://api.groq.com/openai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROQ_API_KEY"
```

---

## Validation Scenarios

### Scenario 1: Provider Initialization (Unit Test Level)

**Objective**: Verify GroqProvider can be created from config.

**Steps**:
```bash
cd /Users/bsuraj/ProductSignal
python -c "
from dotenv import load_dotenv
load_dotenv()
from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='groq', model='gpt-oss-120b')
provider = create_provider(config)
print(f'Provider: {provider.provider_name}')
print(f'Model: {provider.model_name}')
print(f'Base URL: {provider.base_url}')
assert provider.provider_name == 'groq'
print('✅ Provider initialization successful')
"
```

**Expected Output**:
```
Provider: groq
Model: gpt-oss-120b
Base URL: https://api.groq.com/openai/v1
✅ Provider initialization successful
```

**Failure Modes**:
- `ValueError: GROQ_API_KEY environment variable not set` → Set GROQ_API_KEY in .env
- `ValidationError: name must be 'groq' or 'fake'` → Check ProviderConfig validation

---

### Scenario 2: Simple Generation Request (Integration Test Level)

**Objective**: Verify basic generation works against real Groq API.

**Steps**:
```bash
cd /Users/bsuraj/ProductSignal
python -c "
from dotenv import load_dotenv
load_dotenv()
from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='groq', model='gpt-oss-120b')
provider = create_provider(config)

response = provider.generate('Say hello in one word')
print(f'Response: {response.text}')
print(f'Provider: {response.provider}')
print(f'Model: {response.model}')
print(f'Duration: {response.duration_seconds:.2f}s')
assert response.text
assert response.provider == 'groq'
print('✅ Generation successful')
"
```

**Expected Output**:
```
Response: Hello
Provider: groq
Model: gpt-oss-120b
Duration: 1.23s
✅ Generation successful
```

---

### Scenario 3: Classification Pipeline End-to-End (Full Stack Test)

**Objective**: Verify AI Classification page works with Groq provider.

**Steps**:
1. Start the Streamlit app:
   ```bash
   cd /Users/bsuraj/ProductSignal
   streamlit run src/productsignal/app/Home.py
   ```

2. In browser (http://localhost:8501):
   - Create/select a product project (Product Context page)
   - Go to Feedback Ingestion page
   - Import some feedback (use default Kaggle dataset)
   - Go to AI Classification page
   - Verify Groq connection shows as healthy
   - Click "Start Classification"
   - Wait for completion

3. Verify results:
   - Feedback records show classifications
   - All required fields populated:
     - Primary category (12 SaaS categories)
     - Sentiment (positive/negative/neutral/mixed)
     - Severity (low/medium/high/critical)
     - Customer intent
     - Summary
     - Confidence (0-1)
     - Evidence quotes (verbatim substrings)

**Expected Outcome**:
- Classification completes without provider errors
- All feedback records receive valid classifications
- No errors in Streamlit console about Groq connection

---

### Scenario 4: Error Handling Validation

**Objective**: Verify graceful error handling for common failure modes.

#### Test 4a: Missing API Key
```bash
cd /Users/bsuraj/ProductSignal
# Temporarily unset GROQ_API_KEY
unset GROQ_API_KEY
python -c "
from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='groq', model='gpt-oss-120b')
try:
    provider = create_provider(config)
    print('❌ Should have failed')
except ValueError as e:
    print(f'✅ Correct error: {e}')
"
```

**Expected**: `✅ Correct error: API key environment variable 'GROQ_API_KEY' not set...`

#### Test 4b: Invalid Model
```bash
cd /Users/bsuraj/ProductSignal
python -c "
from dotenv import load_dotenv
load_dotenv()
from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='groq', model='nonexistent-model')
provider = create_provider(config)
try:
    response = provider.generate('test')
    print('❌ Should have failed')
except Exception as e:
    print(f'✅ Error handled: {type(e).__name__}')
"
```

**Expected**: Error handled gracefully (LLMResponseError with HTTP 400/404)

#### Test 4c: Timeout Handling
```bash
cd /Users/bsuraj/ProductSignal
python -c "
from dotenv import load_dotenv
load_dotenv()
from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='groq', model='gpt-oss-120b', timeout_seconds=0.001)
provider = create_provider(config)
try:
    response = provider.generate('Write a very long story...' * 1000)
    print('❌ Should have timed out')
except Exception as e:
    print(f'✅ Timeout handled: {type(e).__name__}')
"
```

**Expected**: `✅ Timeout handled: LLMTimeoutError`

---

## Running Tests

### Unit Tests
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/unit/llm/test_groq_provider.py -v
python -m pytest tests/unit/llm/test_provider_config.py -v -k groq
```

### Integration Tests
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/test_llm_provider.py -v -k groq
python -m pytest tests/test_config_vibe.py -v -k groq
```

### Full Test Suite
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/ -x
# Should pass all 476+ tests
```

---

## Expected Test Results

| Test File | Expected Tests | Status |
|-----------|----------------|--------|
| test_groq_provider.py | ~10 tests | ✅ Pass |
| test_provider_config.py | ~5 groq tests | ✅ Pass |
| test_llm_provider.py | ~20 groq tests | ✅ Pass |
| test_config_vibe.py | ~3 groq tests | ✅ Pass |
| **Total** | **~38 groq tests** | ✅ **All Pass** |
| **Full Suite** | **476+ tests** | ✅ **All Pass** |

---

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| `GROQ_API_KEY not set` | .env not loaded or key missing | Check .env file exists and has GROQ_API_KEY |
| `HTTP 401` | Invalid API key | Verify key at console.groq.com |
| `HTTP 429` | Rate limited | Wait and retry; check retry-after header |
| `Connection timeout` | Network/firewall | Check internet connectivity |
| `Model not found` | Typo in model name | Use exact: `gpt-oss-120b` |
| Tests fail | Old Ollama references | Run updated tests with Groq fixtures |

---

## Rollback Plan

If issues cannot be resolved:
1. Revert saas.yaml to use "grok" provider
2. Restore GROK_API_KEY in .env
3. Run existing tests to verify Grok still works
4. Document Groq issues for future iteration