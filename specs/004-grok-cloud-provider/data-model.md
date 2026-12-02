# Data Model: Grok Cloud Provider Configuration

**Feature**: Grok Cloud Provider Configuration (specs/004-grok-cloud-provider/)
**Date**: 2026-11-27

---

## Entities

### 1. ProviderConfig (extends existing in `src/productsignal/config.py`)

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| name | Literal["ollama", "grok", "fake"] | Required | Provider identifier |
| model | str | Required, min_length=1 | Model name (e.g., "gpt-4o", "grok-3") |
| base_url | str | Required, valid URL | API base URL (e.g., "https://api.x.ai/v1") |
| timeout_seconds | float | Required, > 0 | Request timeout in seconds |
| api_key_env | str | Required, min_length=1 | Environment variable name for API key |
| api_key | str | Computed property | Actual API key from environment |

**Validation Rules**:
- `base_url` must be a valid HTTP/HTTPS URL
- `timeout_seconds` must be positive
- `api_key_env` must be non-empty string
- `model` must be non-empty string
- `name` must be one of: "ollama", "grok", "fake"

**Computed Property**:
- `api_key`: Reads from `os.environ[api_key_env]`, raises `ValueError` if not set

---

### 2. GrokCloudProvider (new class in `src/productsignal/llm/grok.py`)

Implements `LLMProvider` protocol from `src/productsignal/llm/base.py`.

| Property/Method | Type | Description |
|-----------------|------|-------------|
| `provider_name` | str | Returns "grok" |
| `model_name` | str | Returns configured model name |
| `generate(prompt, system_prompt, temperature, timeout_seconds)` | LLMResponse | Makes API call to Grok Cloud |

**LLMResponse** (from base.py):
```python
@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    duration_seconds: Optional[float]
    metadata: Dict[str, Any]
```

---

### 3. ProviderConfig (YAML configuration in `config/vibes/saas.yaml`)

```yaml
provider:
  name: "grok"                    # Provider identifier
  model: "gpt-4o"                 # Model name (configurable)
  base_url: "https://api.x.ai/v1" # Grok Cloud API endpoint
  timeout_seconds: 30.0           # Request timeout
  api_key_env: "GROK_API_KEY"     # Environment variable name
```

---

## Relationships

```
ProviderConfig (saas.yaml) 
    → GrokCloudProvider (llm/grok.py)
        → LLMProvider protocol (llm/base.py)
            → ClassificationService (classification/service.py)
                → ClassificationRepository (classification/repository.py)
```

---

## Configuration Flow

```
saas.yaml (provider section)
    → load_vibe_config() in config.py
        → ProviderConfig (with api_key from os.environ)
            → GrokCloudProvider instance
                → ClassificationService.generate()
                    → ClassificationRepository.insert_classification()
                        → SQLite (classifications table)
```

---

## Validation Rules

| Field | Validation |
|-------|------------|
| provider.name | Must be "grok" |
| provider.model | Non-empty string |
| provider.base_url | Valid URL, must be https://api.x.ai/v1 |
| provider.timeout_seconds | > 0, ≤ 300 |
| provider.api_key_env | Non-empty string |
| GROK_API_KEY env var | Must be set at runtime |

---

## Migration Notes

**No database migration needed** — only configuration and provider implementation changes.

Existing tables unchanged:
- `classifications` - stores classification results (unchanged)
- `classification_attempts` - stores failed attempts (unchanged)
- `feedback` - stores original feedback (unchanged)