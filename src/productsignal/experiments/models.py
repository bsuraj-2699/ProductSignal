"""
Pydantic models for Experiment Hypothesis Generation.

Contains all data models used in the experiment hypothesis generation pipeline.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field, field_validator


class ExperimentStatus(str, Enum):
    """Status of an experiment hypothesis."""
    DRAFT = "draft"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    ARCHIVED = "archived"


class ComponentType(str, Enum):
    """Types of hypothesis components."""
    PROBLEM_STATEMENT = "problem_statement"
    HYPOTHESIS_STATEMENT = "hypothesis_statement"
    TARGET_SEGMENT = "target_segment"
    PRIMARY_METRIC = "primary_metric"
    SECONDARY_METRICS = "secondary_metrics"
    TEST_APPROACH = "test_approach"
    GUARDRAILS = "guardrails"


class SupportsType(str, Enum):
    """What aspect an evidence reference supports."""
    PROBLEM_STATEMENT = "problem_statement"
    HYPOTHESIS_STATEMENT = "hypothesis_statement"
    TARGET_SEGMENT = "target_segment"
    PRIMARY_METRIC = "primary_metric"
    SECONDARY_METRICS = "secondary_metrics"
    TEST_APPROACH = "test_approach"
    GUARDRAILS = "guardrails"


class ExperimentComponent(BaseModel):
    """
    Individual component within an experiment hypothesis.
    
    Each component represents one of the 7 required sections of a hypothesis.
    """
    component_type: Literal[
        "problem_statement",
        "hypothesis_statement", 
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails"
    ] = Field(description="Type of hypothesis component")
    
    content: str = Field(description="Component narrative text (may contain inline citations)")
    
    evidence_refs: List[int] = Field(
        default_factory=list,
        description="List of feedback_ids cited in this component"
    )
    
    is_fact: bool = Field(
        default=True,
        description="True = factual claim (requires evidence), False = assumption"
    )
    
    assumptions: List[str] = Field(
        default_factory=list,
        description="List of assumption strings (if is_fact=False)"
    )
    
    is_suggested: Optional[bool] = Field(
        default=None,
        description="True = AI-suggested, False = user-defined/actual"
    )
    
    actual_value: Optional[str] = Field(
        default=None,
        description="Actual measured value (for recorded results)"
    )

    @field_validator("evidence_refs")
    @classmethod
    def validate_evidence_refs(cls, v: List[int], info) -> List[int]:
        """Ensure factual claims have evidence references."""
        if info.data.get("is_fact", True) and not v:
            raise ValueError("Factual claims must have at least one evidence reference")
        return v

    @field_validator("assumptions")
    @classmethod
    def validate_assumptions(cls, v: List[str], info) -> List[str]:
        """Ensure assumptions are provided when is_fact is False."""
        if info.data.get("is_fact", True) is False and not v:
            raise ValueError("Assumptions must be provided when is_fact is False")
        return v


class EvidenceReference(BaseModel):
    """
    Links a hypothesis claim to specific source feedback with verbatim quote.
    """
    feedback_id: int = Field(description="References feedback.feedback_id")
    
    quote: str = Field(description="Verbatim quote from feedback text")
    
    supports: Literal[
        "problem_statement",
        "hypothesis_statement",
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails"
    ] = Field(description="Which component this evidence supports")
    
    relevance_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="0.0-1.0 confidence in relevance"
    )

    @field_validator("quote")
    @classmethod
    def validate_quote_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Evidence quote cannot be empty")
        return v.strip()

    @field_validator("relevance_score")
    @classmethod
    def validate_relevance_score(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and (v < 0.0 or v > 1.0):
            raise ValueError("relevance_score must be between 0.0 and 1.0")
        return v


class ExperimentComponentContainer(BaseModel):
    """Container for all experiment components."""
    problem_statement: str
    hypothesis_statement: str
    target_segment: str
    primary_metric: str
    secondary_metrics: List[str] = Field(default_factory=list)
    test_approach: str
    guardrails: str


class Experiment(BaseModel):
    """
    Core experiment entity representing a generated hypothesis.
    
    Linked to an opportunity and opportunity brief, contains all 7
    required hypothesis components with evidence traceability.
    """
    experiment_id: Optional[int] = None
    opportunity_id: int = Field(description="References opportunities.opportunity_id")
    opportunity_brief_id: int = Field(description="References opportunity_briefs.brief_id")
    product_id: int = Field(description="References products.product_id")
    
    status: Literal["draft", "reviewed", "approved", "archived"] = "draft"
    
    # Core hypothesis components
    problem_statement: str
    hypothesis_statement: str
    target_segment: str
    primary_metric: str
    secondary_metrics: List[str] = Field(default_factory=list)
    test_approach: str
    guardrails: str
    
    # Evidence and metadata
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid_statuses = ["draft", "reviewed", "approved", "archived"]
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {valid_statuses}")
        return v

    def get_components(self) -> Dict[str, str]:
        """Return all 7 components as a dictionary."""
        return {
            "problem_statement": self.problem_statement,
            "hypothesis_statement": self.hypothesis_statement,
            "target_segment": self.target_segment,
            "primary_metric": self.primary_metric,
            "secondary_metrics": ", ".join(self.secondary_metrics) if self.secondary_metrics else "",
            "test_approach": self.test_approach,
            "guardrails": self.guardrails,
        }

    def get_all_components(self) -> Dict[str, Dict[str, Any]]:
        """Return all components with metadata."""
        return {
            "problem_statement": {"content": self.problem_statement},
            "hypothesis_statement": {"content": self.hypothesis_statement},
            "target_segment": {"content": self.target_segment},
            "primary_metric": {"content": self.primary_metric},
            "secondary_metrics": {"content": ", ".join(self.secondary_metrics) if self.secondary_metrics else ""},
            "test_approach": {"content": self.test_approach},
            "guardrails": {"content": self.guardrails},
        }


class ExperimentGenerationRequest(BaseModel):
    """Input parameters for hypothesis generation engine."""
    opportunity_id: int = Field(description="Scored opportunity to generate hypothesis for")
    opportunity_brief_id: int = Field(description="Approved opportunity brief to use as source")
    temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="Generation temperature (0.0-2.0)")
    max_tokens: int = Field(default=8192, gt=0, le=32768, description="Max output tokens")
    include_evidence: bool = Field(default=True, description="Include evidence references in prompt")


class EvidenceReference(BaseModel):
    """Links a hypothesis claim to specific source feedback with verbatim quote."""
    feedback_id: int = Field(description="References feedback.feedback_id")
    quote: str = Field(description="Verbatim quote from feedback text")
    supports: Literal[
        "problem_statement",
        "hypothesis_statement", 
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails"
    ] = Field(description="Which component this evidence supports")
    relevance_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="0.0-1.0 confidence in relevance"
    )

    @field_validator("quote")
    @classmethod
    def validate_quote_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Evidence quote cannot be empty")
        return v.strip()

    @field_validator("relevance_score")
    @classmethod
    def validate_relevance_score(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and (v < 0.0 or v > 1.0):
            raise ValueError("relevance_score must be between 0.0 and 1.0")
        return v


class ValidationResult(BaseModel):
    """Result of validation pipeline after LLM generation."""
    is_valid: bool = Field(description="Overall validation pass/fail")
    unsupported_claims: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of {section, claim, reason} for claims without evidence"
    )
    missing_components: List[str] = Field(
        default_factory=list,
        description="List of missing required component names"
    )
    evidence_coverage: float = Field(
        ge=0.0, le=1.0,
        description="Percentage of factual claims with evidence (0.0-1.0)"
    )
    fact_assumption_ratio: float = Field(
        ge=0.0,
        description="Ratio of facts to assumptions"
    )

    @field_validator("evidence_coverage")
    @classmethod
    def validate_evidence_coverage(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("evidence_coverage must be between 0.0 and 1.0")
        return v


class VersionSnapshot(BaseModel):
    """Point-in-time snapshot of experiment for audit trail."""
    timestamp: datetime = Field(description="UTC timestamp of snapshot")
    user: str = Field(description="User identifier (e.g., 'product_manager')")
    changes: Dict[str, Any] = Field(
        description="{section_name: {old: '...', new: '...'}} or {status: {old: '...', new: '...'}}"
    )
    status_snapshot: str = Field(description="Experiment status at time of snapshot")


class ExperimentGenerationRequest(BaseModel):
    """Input parameters for hypothesis generation engine."""
    opportunity_id: int = Field(description="Scored opportunity to generate hypothesis for")
    opportunity_brief_id: int = Field(description="Approved opportunity brief to use as source")
    temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="Generation temperature (0.0-2.0)")
    max_tokens: int = Field(default=8192, gt=0, le=32768, description="Max output tokens")
    include_evidence: bool = Field(default=True, description="Include evidence references in prompt")


class ValidationResult(BaseModel):
    """Result of validation pipeline after LLM generation."""
    is_valid: bool = Field(description="Overall validation pass/fail")
    unsupported_claims: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of {section, claim, reason} for claims without evidence"
    )
    missing_components: List[str] = Field(
        default_factory=list,
        description="List of missing required section names"
    )
    evidence_coverage: float = Field(
        ge=0.0, le=1.0,
        description="Percentage of factual claims with evidence (0.0-1.0)"
    )
    fact_assumption_ratio: float = Field(
        ge=0.0,
        description="Ratio of facts to assumptions"
    )

    @field_validator("evidence_coverage")
    @classmethod
    def validate_evidence_coverage(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("evidence_coverage must be between 0.0 and 1.0")
        return v


class VersionSnapshot(BaseModel):
    """Point-in-time snapshot of experiment for audit trail."""
    timestamp: datetime = Field(description="UTC timestamp of snapshot")
    user: str = Field(description="User identifier (e.g., 'product_manager')")
    changes: Dict[str, Any] = Field(
        description="{section_name: {old: '...', new: '...'}} or {status: {old: '...', new: '...'}}"
    )
    status_snapshot: str = Field(description="Experiment status at time of snapshot")


class ExperimentGenerationRequest(BaseModel):
    """Input parameters for hypothesis generation engine."""
    opportunity_id: int = Field(description="Scored opportunity to generate hypothesis for")
    opportunity_brief_id: int = Field(description="Approved opportunity brief to use as source")
    temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="Generation temperature (0.0-2.0)")
    max_tokens: int = Field(default=8192, gt=0, le=32768, description="Max output tokens")
    include_evidence: bool = Field(default=True, description="Include evidence references in prompt")


class EvidenceReference(BaseModel):
    """Links a hypothesis claim to specific source feedback with verbatim quote."""
    feedback_id: int = Field(description="References feedback.feedback_id")
    quote: str = Field(description="Verbatim quote from feedback text")
    supports: Literal[
        "problem_statement",
        "hypothesis_statement", 
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails"
    ] = Field(description="Which component this evidence supports")
    relevance_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="0.0-1.0 confidence in relevance"
    )

    @field_validator("quote")
    @classmethod
    def validate_quote_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Evidence quote cannot be empty")
        return v.strip()

    @field_validator("relevance_score")
    @classmethod
    def validate_relevance_score(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and (v < 0.0 or v > 1.0):
            raise ValueError("relevance_score must be between 0.0 and 1.0")
        return v


class ValidationResult(BaseModel):
    """Result of validation pipeline after LLM generation."""
    is_valid: bool = Field(description="Overall validation pass/fail")
    unsupported_claims: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of {section, claim, reason} for claims without evidence"
    )
    missing_components: List[str] = Field(
        default_factory=list,
        description="List of missing required section names"
    )
    evidence_coverage: float = Field(
        ge=0.0, le=1.0,
        description="Percentage of factual claims with evidence (0.0-1.0)"
    )
    fact_assumption_ratio: float = Field(
        ge=0.0,
        description="Ratio of facts to assumptions"
    )

    @field_validator("evidence_coverage")
    @classmethod
    def validate_evidence_coverage(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("evidence_coverage must be between 0.0 and 1.0")
        return v


class VersionSnapshot(BaseModel):
    """Point-in-time snapshot of experiment for audit trail."""
    timestamp: datetime = Field(description="UTC timestamp of snapshot")
    user: str = Field(description="User identifier (e.g., 'product_manager')")
    changes: Dict[str, Any] = Field(
        description="{section_name: {old: '...', new: '...'}} or {status: {old: '...', new: '...'}}"
    )
    status_snapshot: str = Field(description="Experiment status at time of snapshot")


class ExperimentGenerationRequest(BaseModel):
    """Input parameters for hypothesis generation engine."""
    opportunity_id: int = Field(description="Scored opportunity to generate hypothesis for")
    opportunity_brief_id: int = Field(description="Approved opportunity brief to use as source")
    temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="Generation temperature (0.0-2.0)")
    max_tokens: int = Field(default=8192, gt=0, le=32768, description="Max output tokens")
    include_evidence: bool = Field(default=True, description="Include evidence references in prompt")


class Experiment(BaseModel):
    """Core experiment entity representing a generated hypothesis."""
    experiment_id: Optional[int] = None
    opportunity_id: int = Field(description="References opportunities.opportunity_id")
    opportunity_brief_id: int = Field(description="References opportunity_briefs.brief_id")
    product_id: int = Field(description="References products.product_id")
    
    status: Literal["draft", "reviewed", "approved", "archived"] = "draft"
    
    # Core hypothesis components
    problem_statement: str
    hypothesis_statement: str
    target_segment: str
    primary_metric: str
    secondary_metrics: List[str] = Field(default_factory=list)
    test_approach: str
    guardrails: str
    
    # Evidence and metadata
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid_statuses = ["draft", "reviewed", "approved", "archived"]
        if v not in valid_statuses:
            raise ValueError(f"Status must be one of: {valid_statuses}")
        return v


# Error Types
class ExperimentError(Exception):
    """Base exception for experiment-related errors."""
    pass


class OpportunityNotFoundError(Exception):
    """Raised when opportunity is not found."""
    pass


class OpportunityBriefNotFoundError(Exception):
    """Raised when opportunity brief is not found."""
    pass


class NoClassifiedFeedbackError(Exception):
    """Raised when cluster has no classified feedback."""
    pass


class ValidationError(Exception):
    """Raised when validation fails."""
    pass


class LLMProviderError(Exception):
    """Raised when LLM provider call fails."""
    pass


class DatabaseError(Exception):
    """Raised when database operation fails."""
    pass


class ExportError(Exception):
    """Raised when export fails."""
    pass