"""
Models and errors for Experiment Hypothesis generation (PRD Feature 7, spec 009).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from productsignal.evidence import FeedbackItem, SectionValidationResult

# The 7 components, in order (mirrors saas.yaml experiment_hypothesis_template).
COMPONENTS: List[str] = [
    "problem_statement",
    "hypothesis_statement",
    "target_segment",
    "primary_metric",
    "secondary_metrics",
    "test_approach",
    "guardrails",
]

COMPONENT_TITLES: Dict[str, str] = {
    "problem_statement": "Problem statement",
    "hypothesis_statement": "Hypothesis",
    "target_segment": "Target segment",
    "primary_metric": "Primary metric",
    "secondary_metrics": "Secondary metrics",
    "test_approach": "Test approach",
    "guardrails": "Guardrails",
}

# FR-003: every factual claim in these must cite feedback.
EVIDENCE_REQUIRED_COMPONENTS = {"problem_statement", "hypothesis_statement"}

# FR-007: the suggested experiment design. Always labelled "suggested", and
# kept distinct from actual measured results.
SUGGESTED_COMPONENTS = {"target_segment", "primary_metric", "secondary_metrics", "test_approach", "guardrails"}

ComponentName = Literal[
    "problem_statement",
    "hypothesis_statement",
    "target_segment",
    "primary_metric",
    "secondary_metrics",
    "test_approach",
    "guardrails",
]
ExperimentStatus = Literal["draft", "reviewed", "approved", "archived"]

# Spec 009 calls the validation outcome ValidationResult (with missing_components).
ValidationResult = SectionValidationResult


class EvidenceReference(BaseModel):
    """Links a hypothesis claim to source feedback via a verbatim quote."""

    feedback_id: int
    quote: str
    supports: ComponentName
    relevance_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    @field_validator("quote")
    @classmethod
    def _quote_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Evidence quote cannot be empty")
        return v.strip()


class ExperimentComponent(BaseModel):
    """One hypothesis component with its provenance (used for display)."""

    component_type: ComponentName
    content: str
    evidence_refs: List[int] = Field(default_factory=list)
    is_fact: bool = True
    assumptions: List[str] = Field(default_factory=list)
    is_suggested: Optional[bool] = None
    actual_value: Optional[str] = None


class ActualResult(BaseModel):
    """A measured experiment outcome (FR-023), never mixed with suggestions."""

    metric: str
    value: str
    notes: Optional[str] = None
    recorded_at: str
    recorded_by: str


class VersionSnapshot(BaseModel):
    timestamp: datetime
    user: str
    changes: Dict[str, Any]
    status_snapshot: str


class Experiment(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    experiment_id: Optional[int] = None
    opportunity_id: int
    opportunity_brief_id: int
    product_id: int
    status: ExperimentStatus = "draft"

    problem_statement: str
    hypothesis_statement: str
    target_segment: str
    primary_metric: str
    secondary_metrics: List[str] = Field(default_factory=list)
    test_approach: str
    guardrails: str

    evidence_references: List[EvidenceReference] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    actual_results: List[ActualResult] = Field(default_factory=list)
    generation_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def get_components(self) -> Dict[str, str]:
        """All 7 components as text, secondary metrics one per line."""
        return {
            name: "\n".join(self.secondary_metrics) if name == "secondary_metrics" else getattr(self, name)
            for name in COMPONENTS
        }

    def component_values(self) -> Dict[str, Any]:
        """All 7 components with secondary metrics as a list (for validation)."""
        return {name: getattr(self, name) for name in COMPONENTS}


class ExperimentGenerationRequest(BaseModel):
    opportunity_brief_id: int
    opportunity_id: Optional[int] = None  # derived from the brief when omitted
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=8192, gt=0, le=32768)
    include_evidence: bool = True


@dataclass
class ExperimentContext:
    """Everything a hypothesis is generated from."""

    brief: Any  # productsignal.briefs.OpportunityBrief
    opportunity: Dict[str, Any]
    cluster_title: str
    product_name: str
    target_customers: str
    feedback: List[FeedbackItem] = field(default_factory=list)

    @property
    def feedback_pool(self) -> Dict[int, str]:
        return {item.feedback_id: item.text for item in self.feedback}


# --------------------------------------------------------------------- errors


class ExperimentError(Exception):
    """Base class for experiment hypothesis failures."""


class OpportunityNotFoundError(ExperimentError):
    pass


class OpportunityBriefNotFoundError(ExperimentError):
    """The brief does not exist or is not approved (FR-016)."""


class NoClassifiedFeedbackError(ExperimentError):
    pass


class ExperimentNotFoundError(ExperimentError):
    pass


class ValidationError(ExperimentError):
    """Unusable model output, or evidence guardrails block approval."""


class LLMProviderError(ExperimentError):
    pass


class DatabaseError(ExperimentError):
    pass


class ExportError(ExperimentError):
    pass
