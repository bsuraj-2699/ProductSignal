"""
Configuration management for ProductSignal.

Handles loading and validation of Product Vibe configurations from YAML.
"""

from pathlib import Path
from typing import Optional, Dict, Any, List, Literal
from pydantic import BaseModel, Field, field_validator, ConfigDict, model_validator
import yaml
import os
from dotenv import load_dotenv

from ._paths import get_default_config_dir

# Load environment variables from .env file
load_dotenv()


class ScoringWeights(BaseModel):
    """Opportunity scoring weights configuration."""

    frequency: float = Field(..., ge=0.0, le=1.0)
    severity: float = Field(..., ge=0.0, le=1.0)
    segment_impact: float = Field(..., ge=0.0, le=1.0)
    recency: float = Field(..., ge=0.0, le=1.0)
    business_relevance: float = Field(..., ge=0.0, le=1.0)

    @field_validator("frequency", "severity", "segment_impact", "recency", "business_relevance", mode="before")
    @classmethod
    def validate_weight(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("Weights must be between 0.0 and 1.0")
        return v

    def model_post_init(self, __context: Any) -> None:
        total = self.frequency + self.severity + self.segment_impact + self.recency + self.business_relevance
        if abs(total - 1.0) > 0.001:
            raise ValueError(f"Scoring weights must sum to 1.0, got {total}")


class ClusteringConfig(BaseModel):
    """Clustering configuration."""

    similarity_threshold: float = Field(default=0.75, ge=0.0, le=1.0)
    min_cluster_size: int = Field(default=2, ge=2)
    max_clusters: int = Field(default=50, ge=1)
    representative_selection: str = Field(default="centroid")
    embedding_model: str = Field(default="all-MiniLM-L6-v2")


class ClassificationConfig(BaseModel):
    """Classification configuration."""

    batch_size: int = Field(default=10, ge=1)
    max_retries: int = Field(default=5, ge=0)
    timeout_seconds: int = Field(default=30, ge=1)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)


# Rate limiting defaults per provider/model (requests per minute)
# Based on publicly documented limits and conservative estimates
PROVIDER_RATE_LIMITS = {
    "gemini": {
        "gemini-3.5-flash": {"rpm": 1000, "rpd": 250000, "tpm": 4000000},
        "gemini-3.5-flash-lite": {"rpm": 1000, "rpd": 250000, "tpm": 4000000},
        "gemini-3.5-pro": {"rpm": 100, "rpd": 5000, "tpm": 400000},
        "gemini-4-argon": {"rpm": 50, "rpd": 2000, "tpm": 200000},
        "default": {"rpm": 60, "rpd": 1500, "tpm": 200000},
    },
    "anthropic": {
        "claude-3-5-sonnet-20241022": {"rpm": 50, "rpd": 10000, "tpm": 400000},
        "claude-3-5-haiku-20241022": {"rpm": 50, "rpd": 10000, "tpm": 400000},
        "claude-3-opus-20240229": {"rpm": 20, "rpd": 5000, "tpm": 200000},
        "default": {"rpm": 50, "rpd": 10000, "tpm": 400000},
    },
    "openai": {
        "gpt-4o": {"rpm": 500, "rpd": 10000, "tpm": 30000000},
        "gpt-4o-mini": {"rpm": 500, "rpd": 10000, "tpm": 30000000},
        "gpt-4-turbo": {"rpm": 500, "rpd": 10000, "tpm": 30000000},
        "default": {"rpm": 500, "rpd": 10000, "tpm": 30000000},
    },
    "fake": {
        "fake-model": {"rpm": 10000, "rpd": 1000000, "tpm": 10000000},
        "default": {"rpm": 10000, "rpd": 1000000, "tpm": 10000000},
    },
}


def get_rate_limits(provider_name: str, model_name: str) -> dict:
    """
    Get rate limits for a provider/model combination.
    
    Returns dict with: rpm (requests per minute), rpd (requests per day), tpm (tokens per minute)
    Falls back to provider default, then global default.
    """
    provider_limits = PROVIDER_RATE_LIMITS.get(provider_name, {})
    return provider_limits.get(model_name, provider_limits.get("default", {"rpm": 60, "rpd": 1500, "tpm": 200000}))


TARGET_BATCH_SIZE = 20
BATCH_OVERHEAD_SECONDS = 3.0
SECONDS_PER_ITEM = 0.35


def calculate_optimal_batch_config(
    provider_name: str,
    model_name: str,
    total_items: int,
    max_batch_size: int = 50,
    parallel_workers: int = 4,
    safety_factor: float = 0.8,
    rpm: Optional[int] = None,
    rpd: Optional[int] = None,
    tpm: Optional[int] = None,
) -> dict:
    """
    Calculate optimal batch size and estimated completion time based on rate limits.
    
    Args:
        provider_name: LLM provider name (gemini, anthropic, openai, fake)
        model_name: Specific model name
        total_items: Total number of items to classify
        max_batch_size: Maximum items per batch request (default 50)
        parallel_workers: Number of parallel workers (default 4)
        safety_factor: Safety margin for rate limits (0.8 = 80% of limit)
        rpm: Optional custom RPM (requests per minute) - overrides provider default
        rpd: Optional custom RPD (requests per day) - overrides provider default
        tpm: Optional custom TPM (tokens per minute) - overrides provider default
    
    Returns:
        Dict with recommended batch_size, estimated_batches, estimated_time_minutes, rpm_used
    """
    if rpm is not None:
        limits_rpm = rpm
    else:
        limits = get_rate_limits(provider_name, model_name)
        limits_rpm = limits["rpm"]
    rpm = limits_rpm
    
    # Calculate max requests per minute with safety factor
    effective_rpm = int(rpm * safety_factor)
    
    # Batch size: model output is generated token by token, so one huge batch
    # is one long serial answer (and a bigger loss when it fails). ~20 items
    # per request run in parallel measured ~3-7x faster than 50 x 4 workers
    # on gemini-3.5-flash-lite (100 rows: 7-21s vs 22-50s).
    recommended_batch_size = max(1, min(max_batch_size, TARGET_BATCH_SIZE, total_items or 1))
    num_batches = (total_items + recommended_batch_size - 1) // recommended_batch_size

    # Time: waves of parallel requests; each request takes roughly a fixed
    # overhead plus time per item (~170 output tokens per row). Requests per
    # minute can also cap throughput.
    seconds_per_batch = BATCH_OVERHEAD_SECONDS + SECONDS_PER_ITEM * recommended_batch_size
    waves = -(-num_batches // max(1, parallel_workers))
    minutes_by_concurrency = waves * seconds_per_batch / 60
    minutes_by_rpm = num_batches / max(1, effective_rpm)
    estimated_time_minutes = max(minutes_by_concurrency, minutes_by_rpm)

    return {
        "recommended_batch_size": recommended_batch_size,
        "estimated_batches": num_batches,
        "estimated_time_minutes": round(estimated_time_minutes, 1),
        "provider_rpm": rpm,
        "effective_rpm": effective_rpm,
        "parallel_workers": parallel_workers,
        "safety_factor": safety_factor,
    }


class ProviderConfig(BaseModel):
    """
    LLM provider configuration for AI classification.

    There are no silent fallbacks: every vibe YAML must name a provider and a
    model explicitly, so a missing or misconfigured provider surfaces at
    configuration load time instead of failing obscurely at inference time.
    """

    model_config = ConfigDict(extra="forbid")

    name: Literal["gemini", "anthropic", "openai", "fake"] = Field(
        ..., description="LLM backend to use for classification"
    )
    model: str = Field(
        ..., min_length=1, description="Model name as known by the provider"
    )
    base_url: Optional[str] = Field(
        default=None,
        description="API base URL (ignored by non-HTTP providers)",
    )
    timeout_seconds: float = Field(
        default=30.0, gt=0, le=300, description="Per-request timeout in seconds"
    )
    temperature: float = Field(
        default=0.1, ge=0.0, le=2.0, description="Generation temperature"
    )
    api_key_env: Optional[str] = Field(
        default=None,
        min_length=1,
        description="Environment variable name for API key",
    )
    # Rate limiting config (optional - uses defaults if not specified)
    rpm: Optional[int] = Field(
        default=None,
        ge=1,
        description="Requests per minute limit (optional, uses provider default if not set)"
    )
    rpd: Optional[int] = Field(
        default=None,
        ge=1,
        description="Requests per day limit (optional, uses provider default if not set)"
    )
    tpm: Optional[int] = Field(
        default=None,
        ge=1,
        description="Tokens per minute limit (optional, uses provider default if not set)"
    )
    max_batch_size: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="Maximum items per batch request (default 50)"
    )
    parallel_workers: Optional[int] = Field(
        default=None,
        ge=1,
        le=16,
        description="Maximum requests in flight for batch processing; the adaptive limiter may run fewer"
    )

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must be an http:// or https:// URL")
        return v.rstrip("/")

    @field_validator("model")
    @classmethod
    def validate_model(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("model must be a non-empty name")
        return v

    @field_validator("base_url", "model", "api_key_env", "temperature", "timeout_seconds", mode="before")
    @classmethod
    def resolve_env_vars(cls, v: str) -> str:
        """Resolve ${VAR} environment variables in string values."""
        if isinstance(v, str):
            return os.path.expandvars(v)
        return v

    @model_validator(mode="after")
    def set_provider_defaults(self) -> "ProviderConfig":
        """Set provider-specific defaults after validation."""
        provider_defaults = {
            "gemini": {
                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                "model": "gemini-3.5-flash-lite",
                "api_key_env": "GEMINI_API_KEY",
                "rpm": 1000,
                "rpd": 250000,
                "tpm": 4000000,
                "max_batch_size": 50,
                "parallel_workers": 8,
            },
            "anthropic": {
                "base_url": "https://api.anthropic.com/v1",
                "model": "claude-3-5-sonnet-20241022",
                "api_key_env": "ANTHROPIC_API_KEY",
                "rpm": 50,
                "rpd": 10000,
                "tpm": 400000,
                "max_batch_size": 20,
                "parallel_workers": 4,
            },
            "openai": {
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o",
                "api_key_env": "OPENAI_API_KEY",
                "rpm": 500,
                "rpd": 10000,
                "tpm": 30000000,
                "max_batch_size": 50,
                "parallel_workers": 8,
            },
            "fake": {
                "base_url": "http://localhost:11434",  # Not used for fake provider
                "model": "fake-model",
                "api_key_env": "FAKE_API_KEY",
                "rpm": 10000,
                "rpd": 1000000,
                "tpm": 10000000,
                "max_batch_size": 100,
                "parallel_workers": 4,
            },
        }
        
        defaults = provider_defaults.get(self.name, {})
        
        if self.base_url is None or self.base_url == "":
            self.base_url = defaults.get("base_url", "https://generativelanguage.googleapis.com/v1beta")
        
        if self.model is None or self.model == "":
            self.model = defaults.get("model", "gemini-3.5-flash-lite")
        
        if self.api_key_env is None or self.api_key_env == "":
            self.api_key_env = defaults.get("api_key_env", "GEMINI_API_KEY")
        
        # Set rate limiting defaults
        if self.rpm is None:
            self.rpm = defaults.get("rpm", 60)
        if self.rpd is None:
            self.rpd = defaults.get("rpd", 1500)
        if self.tpm is None:
            self.tpm = defaults.get("tpm", 200000)
        if self.max_batch_size is None:
            self.max_batch_size = defaults.get("max_batch_size", 50)
        if self.parallel_workers is None:
            self.parallel_workers = defaults.get("parallel_workers", 4)
        
        # Ensure base_url is valid
        if self.base_url and not self.base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must be an http:// or https:// URL")
        if self.base_url:
            self.base_url = self.base_url.rstrip("/")
        
        return self

    def get_rate_limits(self) -> dict:
        """Get rate limits for this provider/model combination."""
        return {
            "rpm": self.rpm,
            "rpd": self.rpd,
            "tpm": self.tpm,
        }

    def calculate_optimal_batch_config(self, total_items: int, safety_factor: float = 0.8) -> dict:
        """
        Calculate optimal batch size and estimated completion time based on rate limits.
        
        Args:
            total_items: Total number of items to classify
            safety_factor: Safety margin for rate limits (0.8 = 80% of limit)
        
        Returns:
            Dict with recommended batch_size, estimated_batches, estimated_time_minutes, etc.
        """
        return calculate_optimal_batch_config(
            provider_name=self.name,
            model_name=self.model,
            total_items=total_items,
            max_batch_size=self.max_batch_size,
            parallel_workers=self.parallel_workers,
            safety_factor=safety_factor,
            rpm=self.rpm,
            rpd=self.rpd,
            tpm=self.tpm,
        )

    @property
    def api_key(self) -> str:
        """Get API key from environment variable.

        Raises:
            ValueError: If environment variable is not set.
        """
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ValueError(
                f"API key environment variable '{self.api_key_env}' not set. "
                f"Please set {self.api_key_env} in your environment."
            )
        return key

    @property
    def api_key(self) -> str:
        """Get API key from environment variable.

        Raises:
            ValueError: If environment variable is not set.
        """
        key = os.environ.get(self.api_key_env)
        if not key:
            raise ValueError(
                f"API key environment variable '{self.api_key_env}' not set. "
                f"Please set {self.api_key_env} in your environment."
            )
        return key


class EvidenceGuardrails(BaseModel):
    """Evidence traceability guardrails."""

    require_evidence_references: bool = True
    distinguish_facts_from_assumptions: bool = True
    flag_unsupported_claims: bool = True
    preserve_original_feedback: bool = True
    max_claims_without_evidence: int = 0


class ProductVibe(BaseModel):
    """
    Product Vibe configuration model.

    Defines the analytical lens for a specific product type/category.
    Loaded from YAML configuration files.
    """

    product_type: str = Field(..., description="Product type: service_based or consumer_facing")
    product_category: str = Field(..., description="Product category: saas, fintech, mobile_app, etc.")

    analytical_focus: List[str] = Field(default_factory=list, description="Analytical focus areas")
    classification_taxonomy: Dict[str, Any] = Field(default_factory=dict, description="Classification categories and descriptions")
    scoring_weights: ScoringWeights = Field(..., description="Opportunity scoring weights")
    analytical_questions: Dict[str, List[str]] = Field(default_factory=dict, description="Analytical questions by category")
    confidence_review_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    opportunity_brief_sections: List[str] = Field(default_factory=list)
    experiment_hypothesis_template: List[str] = Field(default_factory=list)
    evidence_guardrails: EvidenceGuardrails = Field(default_factory=EvidenceGuardrails)
    clustering: ClusteringConfig = Field(default_factory=ClusteringConfig)
    classification: ClassificationConfig = Field(default_factory=ClassificationConfig)
    provider: ProviderConfig = Field(
        ..., description="LLM provider used for AI classification"
    )

    @field_validator("product_type")
    @classmethod
    def validate_product_type(cls, v: str) -> str:
        valid_types = {"service_based", "consumer_facing"}
        if v not in valid_types:
            raise ValueError(f"product_type must be one of {valid_types}")
        return v

    def get_primary_categories(self) -> List[str]:
        """Get list of valid primary classification categories."""
        return self.classification_taxonomy.get("primary_categories", [])

    def get_category_description(self, category: str) -> Optional[str]:
        """Get description for a classification category."""
        descriptions = self.classification_taxonomy.get("category_descriptions", {})
        return descriptions.get(category)

    def is_valid_category(self, category: str) -> bool:
        """Check if a category is valid for this vibe."""
        return category in self.get_primary_categories()


# Configuration cache
_vibe_cache: Dict[str, ProductVibe] = {}


def load_vibe_config(vibe_key: str, config_dir: Optional[Path] = None) -> ProductVibe:
    """
    Load a Product Vibe configuration from YAML.

    Args:
        vibe_key: The vibe identifier (e.g., "saas")
        config_dir: Optional custom config directory. Defaults to project_root/config/vibes/

    Returns:
        Validated ProductVibe instance

    Raises:
        FileNotFoundError: If vibe configuration file doesn't exist
        ValueError: If configuration validation fails
    """
    # Cache key includes resolved config_dir to support multiple config directories (F5)
    if config_dir is None:
        config_dir = get_default_config_dir()
    else:
        config_dir = config_dir.resolve()
    
    cache_key = f"{vibe_key}:{config_dir}"
    if cache_key in _vibe_cache:
        return _vibe_cache[cache_key]

    config_path = config_dir / f"{vibe_key}.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"Vibe configuration not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        raw_yaml = f.read()

    # Resolve environment variables in YAML (e.g., ${VAR_NAME})
    expanded_yaml = os.path.expandvars(raw_yaml)
    raw_config = yaml.safe_load(expanded_yaml)

    vibe = ProductVibe(**raw_config)
    _vibe_cache[cache_key] = vibe
    return vibe


def get_cached_vibe(vibe_key: str, config_dir: Optional[Path] = None) -> Optional[ProductVibe]:
    """Get a cached vibe configuration without loading from disk."""
    if config_dir is None:
        config_dir = get_default_config_dir()
    else:
        config_dir = config_dir.resolve()
    cache_key = f"{vibe_key}:{config_dir}"
    return _vibe_cache.get(cache_key)


def clear_vibe_cache() -> None:
    """Clear the vibe configuration cache."""
    _vibe_cache.clear()


def list_available_vibes(config_dir: Optional[Path] = None) -> List[str]:
    """List available vibe configuration keys."""
    if config_dir is None:
        config_dir = get_default_config_dir()

    if not config_dir.exists():
        return []

    return [f.stem for f in config_dir.glob("*.yaml")]


# Global active vibe (set during product context initialization)
_active_vibe: Optional[ProductVibe] = None


def set_active_vibe(vibe: ProductVibe) -> None:
    """Set the globally active vibe for the current session."""
    global _active_vibe
    _active_vibe = vibe


def get_active_vibe() -> Optional[ProductVibe]:
    """Get the currently active vibe."""
    return _active_vibe


def require_active_vibe() -> ProductVibe:
    """Get the active vibe or raise an error if not set."""
    if _active_vibe is None:
        raise RuntimeError("No active Product Vibe. Initialize product context first.")
    return _active_vibe