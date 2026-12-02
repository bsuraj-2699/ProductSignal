# Quickstart: Multi-LLM Provider Validation Guide

**Feature**: Multi-LLM Provider Factory  
**Date**: 2026-11-29  
**Status**: Draft

---

## Prerequisites

### 1. Get API Keys

You need at least one provider API key:

| Provider | Get Key At | Env Variable |
|----------|------------|--------------|
| **Gemini** | https://aistudio.google.com/app/apikey | `GEMINI_API_KEY` |
| **Anthropic** | https://console.anthropic.com/ | `ANTHROPIC_API_KEY` |
| **OpenAI** | https://platform.openai.com/api-keys | `OPENAI_API_KEY` |

### 2. Install Dependencies

```bash
cd /Users/bsuraj/ProductSignal
pip install -e .
# Or manually install new dependencies:
pip install google-generativeai anthropic openai python-dotenv
```

---

## Configuration

### 1. Copy .env.example to .env

```bash
cp .env.example .env
```

### 2. Configure Your Provider

Edit `.env` with your chosen provider and API key:

#### Option A: Explicit Provider (Recommended)
```bash
# Use Gemini
LLM_PROVIDER=gemini
LLM_MODEL=gemini-1.5-pro
GEMINI_API_KEY=your-gemini-key-here

# Or use Anthropic
# LLM_PROVIDER=anthropic
# LLM_MODEL=claude-3-5-sonnet-20241022
# ANTHROPIC_API_KEY=your-anthropic-key-here

# Or use OpenAI
# LLM_PROVIDER=openai
# LLM_MODEL=gpt-4o
# OPENAI_API_KEY=your-openai-key-here
```

#### Option B: Auto-Detection (Priority: Gemini > Anthropic > OpenAI)
```bash
# Just set API keys, no LLM_PROVIDER needed
GEMINI_API_KEY=your-gemini-key-here
# ANTHROPIC_API_KEY=your-anthropic-key-here
# OPENAI_API_KEY=your-openai-key-here
```

### 3. Update saas.yaml (Optional)

The `config/vibes/saas.yaml` supports environment variable interpolation:

```yaml
llm:
  provider: ${LLM_PROVIDER}
  model: ${LLM_MODEL}
  base_url: ${LLM_BASE_URL}
  timeout_seconds: ${LLM_TIMEOUT_SECONDS}
  temperature: ${LLM_TEMPERATURE}
  api_key_env: ${LLM_API_KEY_ENV}
```

Environment variables take precedence over YAML defaults.

---

## Validation Scenarios

### Scenario 1: Provider Initialization (Unit Test Level)

**Objective**: Verify provider factory creates correct provider instance.

**Steps**:
```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ['GEMINI_API_KEY'] = 'test-key'

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='gemini', model='gemini-1.5-pro')
provider = create_provider(config)
print(f'Provider: {provider.provider_name}')
print(f'Model: {provider.model_name}')
print(f'Base URL: {provider.base_url}')
assert provider.provider_name == 'gemini'
print('✅ Provider initialization successful')
"
```

**Expected Output**:
```
Provider: gemini
Model: gemini-1.5-pro
Base URL: https://generativelanguage.googleapis.com/v1beta
✅ Provider initialization successful
```

**Failure Modes**:
- `ValueError: GEMINI_API_KEY environment variable not set` → Set GEMINI_API_KEY in .env
- `ValidationError: name must be 'gemini', 'anthropic', 'openai', or 'fake'` → Check LLM_PROVIDER value

---

### Scenario 2: Simple Generation Request (Integration Test Level)

**Objective**: Verify basic generation works against real API.

```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ['GROQ_API_KEY'] = 'your-key'  # Not used but required for config

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='gemini', model='gemini-1.5-pro')
provider = create_provider(config)

response = provider.generate('Say hello in one word')
print(f'Response: {response.text}')
print(f'Provider: {response.provider}')
print(f'Model: {response.model}')
print(f'Duration: {response.duration_seconds:.2f}s')
assert response.text
assert response.provider == 'gemini'
print('✅ Generation successful')
"
```

**Expected Output**:
```
Response: Hello!
Provider: gemini
Model: gemini-1.5-pro
Duration: 1.23s
✅ Generation successful
```

---

### Scenario 3: Classification Pipeline End-to-End (Full Stack Test)

**Objective**: Verify AI Classification page works with multi-provider factory.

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
   - Verify provider connection shows as healthy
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
     - **Provider field shows correct provider name (gemini/anthropic/openai)**

**Expected Outcome**:
- Classification completes without provider errors
- All feedback records receive valid classifications
- No errors in Streamlit console about provider initialization

---

### Scenario 4: Provider Switching Validation

**Objective**: Verify switching providers works without code changes.

```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ['GEMINI_API_KEY'] = 'test-key'
os.environ['ANTHROPIC_API_KEY'] = 'test-key'
os.environ['OPENAI_API_KEY'] = 'test-key'

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

for provider_name in ['gemini', 'anthropic', 'openai', 'fake']:
    os.environ['LLM_PROVIDER'] = provider_name
    config = ProviderConfig(name=provider_name, model='test-model')
    provider = create_provider(config)
    print(f'{provider_name}: provider={provider.provider_name}, model={provider.model_name}')
    assert provider.provider_name == provider_name

# Test default priority: Gemini > Anthropic > OpenAI
del os.environ['LLM_PROVIDER']
config = ProviderConfig(name='fake', model='test')  # Will fail, but shows default logic
print('✅ Provider switching works correctly')
"
```

**Expected Output**:
```
gemini: provider=gemini, model=test-model
anthropic: provider=anthropic, model=test-model
openai: provider=openai, model=test-model
fake: provider=fake, model=test-model
✅ Provider switching works correctly
```

---

### Scenario 5: Error Handling Validation

#### Test 5a: Missing API Key
```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ.pop('GEMINI_API_KEY', None)
os.environ.pop('ANTHROPIC_API_KEY', None)
os.environ.pop('OPENAI_API_KEY', None)
os.environ.pop('LLM_PROVIDER', None)

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='gemini', model='gemini-1.5-pro')
try:
    provider = create_provider(config)
    print('❌ Should have failed')
except ValueError as e:
    print(f'✅ Correct error: {e}')
"
```

**Expected**: `✅ Correct error: API key environment variable 'GEMINI_API_KEY' not set...`

#### Test 5b: Invalid Model
```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ['GEMINI_API_KEY'] = 'test-key'

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='gemini', model='invalid-model-name')
provider = create_provider(config)
try:
    response = provider.generate('test')
    print('❌ Should have failed')
except Exception as e:
    print(f'✅ Error handled: {type(e).__name__}: {str(e)[:80]}')
"
```

**Expected**: HTTP 404/400 error with clear message about model not found.

#### Test 5c: Timeout Handling
```bash
cd /Users/bsuraj/ProductSignal
python -c "
import os
os.environ['GROQ_API_KEY'] = 'test-key'  # Using fake provider for timeout test

from productsignal.config import ProviderConfig
from productsignal.llm import create_provider

config = ProviderConfig(name='fake', model='test', timeout_seconds=0.001)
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
python -m pytest tests/unit/llm/test_gemini_provider.py -v
python -m pytest tests/unit/llm/test_anthropic_provider.py -v
python -m pytest tests/unit/llm/test_openai_provider.py -v
python -m pytest tests/unit/llm/test_provider_factory.py -v
```

### Integration Tests
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/test_llm_provider.py -v
python -m pytest tests/test_config_vibe.py -v -k groq
```

### Classification Service Tests
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/test_classification_service.py -v
```

### Full Test Suite
```bash
cd /Users/bsuraj/ProductSignal
python -m pytest tests/ -x
# Should pass all 483+ tests
```

---

## Expected Test Results

| Test File | Expected Tests | Status |
|-----------|----------------|--------|
| test_gemini_provider.py | ~10 tests | ✅ Pass |
| test_anthropic_provider.py | ~10 tests | ✅ Pass |
| test_openai_provider.py | ~10 tests | ✅ Pass |
| test_provider_factory.py | ~5 tests | ✅ Pass |
| test_provider_config.py | ~14 tests | ✅ Pass |
| test_llm_provider.py | ~35 tests | ✅ Pass |
| test_config_vibe.py | ~35 tests | ✅ Pass |
| test_classification_service.py | ~20 tests | ✅ Pass |
| **Total** | **~150 new + existing** | ✅ **All Pass** |

---

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| `GROQ_API_KEY not set` | Old Groq config in .env | Remove GROQ_API_KEY, use new provider keys |
| `ModuleNotFoundError: google-generativeai` | Missing dependency | `pip install google-generativeai` |
| `ModuleNotFoundError: anthropic` | Missing dependency | `pip install anthropic` |
| `ModuleNotFoundError: openai` | Missing dependency | `pip install openai` |
| `HTTP 401` | Invalid API key | Verify key at provider console |
| `HTTP 429` | Rate limited | Wait and retry; check rate limits |
| `HTTP 404` | Model not found | Check model name spelling, use valid model |
| `HTTP 400` | Bad request | Check prompt format, model compatibility |

---

## Rollback Plan

If issues cannot be resolved:
1. Revert saas.yaml to use "fake" provider
2. Restore GROK_API_KEY in .env
3. Run existing tests to verify Grok still works
4. Document issues for future iteration