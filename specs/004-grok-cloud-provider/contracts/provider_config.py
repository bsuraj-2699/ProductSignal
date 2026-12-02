# Contract: ProviderConfig

**Feature**: Grok Cloud Provider Configuration  
**Protocol**: Pydantic model (configuration)  
**Purpose**: Configuration model for LLM providers including Grok Cloud

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, ConfigDict
from pydantic_settings import BaseSettings
import os


class ProviderConfig(BaseSettings):
    """Configuration for LLM provider.
    
    Supports multiple providers: ollama, grok, fake.
    Loads configuration from YAML and environment variables.
    """
    
    model_config = ConfigDict(
        extra="forbid",
        env_prefix="GROK_",  # for Grok-specific env vars
        extra="ignore"
    )
    
    # Provider identification
    name: Literal["ollama", "grok", "fake"] = Field(
        ..., description="Provider identifier"
    )
    
    # Model configuration
    model: str = Field(..., min_length=1, description="Model name")
    
    # API endpoint
    base_url: str = Field(..., description="API base URL")
    
    # Request timeout
    timeout_seconds: float = Field(..., gt=0, le=300, description="Request timeout")
    
    # Environment variable name for API key
    api_key_env: str = Field(
        default="GROK_API_KEY",
        min_length=1,
        description="Environment variable name for API key"
    )
    
    # Grok-specific settings (optional)
    grok_organization: Optional[str] = Field(
        default=None, description="Grok Cloud organization ID"
    )
    
    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        """Validate base URL format."""
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v.rstrip("/")
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        """Validate model name is not empty."""
        if not v or not v.strip():
            raise ValueError("Model name cannot be empty")
        return v.strip()
    
    @property
    def api_key(self) -> str:
        """Get API key from environment variable.
        
        Raises:
            ValueError: If environment variable is not set
        """
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ValueError(
                f"API key environment variable '{self.api_key_env}' not set. "
                f"Please set {self.api_key_env} in your environment."
            )
        return key


# Predefined provider configurations for common setups
GROK_DEFAULT_CONFIG = ProviderConfig(
    name="grok",
    model="gpt-4o",
    base_url="https://api.x.ai/v1",
    timeout_seconds=30.0,
    api_key_env="GROK_API_KEY",
)

OLLAMA_DEFAULT_CONFIG = ProviderConfig(
    name="ollama",
    model="qwen2.5:7b",
    base_url="http://localhost:11434",
    timeout_seconds=30.0,
    api_key_env="",  # Not used for Ollama
)

FAKE_DEFAULT_CONFIG = ProviderConfig(
    name="fake",
    model="fake-model",
    base_url="http://fake.local",
    timeout_seconds=1.0,
    api_key_env="",
)
```

### Usage in saas.yaml

```yaml
provider:
  name: "grok"
  model: "gpt-4o"
  base_url: "https://api.x.ai/v1"
  timeout_seconds: 30.0
  api_key_env: "GROK_API_KEY"
```

### Validation Rules

| Field | Rule |
|-------|------|
| name | Must be "ollama", "grok", or "fake" |
| model | Non-empty string |
| base_url | Valid HTTP/HTTPS URL |
| timeout_seconds | > 0 and ≤ 300 |
| api_key_env | Non-empty string (for grok) |
| grok_organization | Optional string |

### Error Handling

```python
class ProviderConfigError(Exception):
    """Raised when provider configuration is invalid."""
    pass


class MissingAPIKeyError(ProviderConfigError):
    """Raised when API key environment variable is not set."""
    pass
```