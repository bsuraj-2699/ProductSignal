"""
Pydantic models for Opportunity Scoring prioritization.

Defines request/response models for API boundaries and internal domain models
used between prioritization components.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
from dataclasses import dataclass
import numpy as np
from numpy.typing import NDArray


# ============================================================
# Request/Response Models (API boundaries)
# ============================================================

class ScoringRunRequest(BaseModel):
    """Request to run scoring for a product."""
    model_config = ConfigDict(extra="forbid")
    
    product_id: int = Field(..., description="Product ID to score")
    # Optional cluster filtering (not in MVP)


class ScoringRunResponse(BaseModel):
    """Response from scoring run."""
    opportunities_created: int
    opportunities_updated: int
    total_processed: int
    duration_seconds: float
    metadata: Dict[str, Any]


class OpportunityListResponse(BaseModel):
    """Opportunity summary for list view."""
    opportunity_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    status: str
    missing_information: List[str]
    created_at: str  # ISO format


class OpportunityDetailResponse(BaseModel):
    """Opportunity with evidence for detail view."""
    opportunity_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str]
    missing_information: List[str]
    status: str
    created_at: str
    updated_at: str
    evidence: List["ClusterMemberResponse"]


class ClusterMemberResponse(BaseModel):
    """Feedback member in a cluster."""
    feedback_id: int
    similarity_score: float
    is_representative: bool
    feedback_text: str
    source: Optional[str]
    created_at: Optional[str]
    customer_segment: Optional[str]


class OpportunityReviewRequest(BaseModel):
    """Request to review/update opportunity status."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    status: str = Field(..., pattern="^(reviewed|approved|rejected)$")


class EvidenceCreateRequest(BaseModel):
    """Request to add evidence to an opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str = Field(..., pattern="^(direct_quote|aggregated_statistic|pattern_observation)$")
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    note: Optional[str] = None


# ============================================================
# Internal Domain Models (used by service/repository)
# ============================================================

@dataclass(frozen=True)
class DimensionScore:
    """One dimension's score with metadata."""
    score: int
    reasoning: str
    raw_input: Any
    weight: float
    missing_data: bool
    evidence_refs: List[str]


@dataclass(frozen=True)
class DimensionRecommendation:
    """LLM's recommended score for one dimension."""
    dimension: str
    score: int
    reasoning: str
    evidence_refs: List[str]


@dataclass(frozen=True)
class ScoreAdvisorResult:
    """LLM's complete scoring advisory result."""
    recommendations: List["DimensionRecommendation"]
    overall_rationale: str
    confidence: float


@dataclass(frozen=True)
class OpportunityScore:
    """Complete scoring result for one cluster."""
    cluster_id: int
    opportunity_score: float
    weighted_sum: float
    dimension_scores: Dict[str, int]
    dimension_reasoning: Dict[str, str]
    dimension_weights: Dict[str, float]
    missing_information: List[str]
    scoring_rationale: str
    llm_confidence: float
    scoring_weights_used: Dict[str, float]


@dataclass(frozen=True)
class ScoringResult:
    """Complete scoring result for a product."""
    scores: List["OpportunityScore"]
    total_clusters: int
    duration_seconds: float
    metadata: Dict[str, Any]


@dataclass(frozen=True)
class ScoringPipelineResult:
    """Complete pipeline result."""
    opportunities_created: int
    opportunities_updated: int
    total_processed: int
    duration_seconds: float
    metadata: Dict[str, Any]


@dataclass(frozen=True)
class ScoringRunResult:
    """Result of a scoring run."""
    opportunities_created: int
    opportunities_updated: int
    total_processed: int
    duration_seconds: float
    metadata: Dict[str, Any]


# ============================================================
# Clustering Domain Models (used by clustering pipeline)
# ============================================================

@dataclass(frozen=True)
class ClusterAssignment:
    """One feedback's cluster assignment."""
    feedback_id: int
    cluster_id: int
    similarity_to_centroid: float
    is_representative: bool


@dataclass(frozen=True)
class ClusterResult:
    """Complete clustering result."""
    assignments: List[ClusterAssignment]
    cluster_centroids: Dict[int, NDArray[np.float32]]
    unclustered_feedback_ids: List[int]
    metadata: Dict[str, Any]


@dataclass(frozen=True)
class ClusterNamingResult:
    """Result from LLM cluster naming."""
    problem_title: str
    problem_description: str


@dataclass(frozen=True)
class ClusteringPipelineResult:
    """Complete clustering pipeline result."""
    clusters_created: int
    feedback_clustered: int
    feedback_unclustered: int
    cluster_ids: List[int]
    duration_seconds: float
    metadata: Dict[str, Any]


# ============================================================
# Validation Helpers
# ============================================================

def validate_dimension_score(score: int) -> int:
    """Validate dimension score is 1-5."""
    if not 1 <= score <= 5:
        raise ValueError(f"Dimension score must be 1-5, got {score}")
    return score


def validate_opportunity_score(score: float) -> float:
    """Validate opportunity score is 20-100."""
    if not 20.0 <= score <= 100.0:
        raise ValueError(f"Opportunity score must be 20-100, got {score}")
    return round(score, 1)


def validate_scoring_weights(weights: Dict[str, float]) -> Dict[str, float]:
    """Validate scoring weights sum to 1.0 and have all 5 dimensions."""
    required = {"frequency", "severity", "segment_impact", "recency", "business_relevance"}
    if set(weights.keys()) != required:
        raise ValueError(f"Weights must have exactly these keys: {required}")
    total = sum(weights.values())
    if abs(total - 1.0) > 0.001:
        raise ValueError(f"Weights must sum to 1.0, got {total}")
    return weights


def validate_opportunity_status(status: str) -> str:
    """Validate opportunity status."""
    valid = {"identified", "reviewed", "approved", "rejected", "archived"}
    if status not in valid:
        raise ValueError(f"Invalid status '{status}'. Must be one of: {valid}")
    return status


def validate_evidence_type(ev_type: str) -> str:
    """Validate evidence type."""
    valid = {"direct_quote", "aggregated_statistic", "pattern_observation"}
    if ev_type not in valid:
        raise ValueError(f"Invalid evidence type '{ev_type}'. Must be one of: {valid}")
    return ev_type


def validate_relevance_score(score: float) -> float:
    """Validate evidence relevance score is 0-1."""
    if not 0.0 <= score <= 1.0:
        raise ValueError(f"Relevance score must be 0-1, got {score}")
    return score


# ============================================================
# Additional Request/Response Models
# ============================================================

class OpportunityCreate(BaseModel):
    """Input for creating a new opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    product_id: int
    cluster_id: int
    opportunity_score: float = Field(..., ge=20.0, le=100.0)
    frequency_score: int = Field(..., ge=1, le=5)
    severity_score: int = Field(..., ge=1, le=5)
    segment_impact_score: int = Field(..., ge=1, le=5)
    recency_score: int = Field(..., ge=1, le=5)
    business_relevance_score: int = Field(..., ge=1, le=5)
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str] = None
    missing_information: Optional[List[str]] = None


class OpportunityUpdate(BaseModel):
    """Input for updating an existing opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_score: Optional[float] = Field(default=None, ge=20.0, le=100.0)
    scoring_rationale: Optional[str] = None
    missing_information: Optional[List[str]] = None
    status: Optional[str] = Field(default=None, pattern="^(identified|reviewed|approved|rejected|archived)$")


class EvidenceCreate(BaseModel):
    """Input for creating opportunity evidence."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str = Field(..., pattern="^(direct_quote|aggregated_statistic|pattern_observation)$")
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    note: Optional[str] = None


class ScoringRunRequest(BaseModel):
    """Request to run scoring for a product."""
    model_config = ConfigDict(extra="forbid")
    
    product_id: int = Field(..., description="Product ID to score")


class ScoringRunResponse(BaseModel):
    """Response from scoring run."""
    opportunities_created: int
    opportunities_updated: int
    total_processed: int
    duration_seconds: float
    metadata: Dict[str, Any]


class OpportunityReviewRequest(BaseModel):
    """Request to review/update opportunity status."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    status: str = Field(..., pattern="^(reviewed|approved|rejected)$")


class MergeClustersRequest(BaseModel):
    """Request to merge two clusters."""
    model_config = ConfigDict(extra="forbid")
    
    source_cluster_id: int
    target_cluster_id: int


class SplitClusterRequest(BaseModel):
    """Request to split a cluster."""
    model_config = ConfigDict(extra="forbid")
    
    cluster_id: int
    feedback_ids: List[int] = Field(..., min_length=1)
    new_title: str = Field(..., min_length=1, max_length=80)
    new_description: Optional[str] = Field(default=None, max_length=300)


class MoveFeedbackRequest(BaseModel):
    """Request to move feedback between clusters."""
    model_config = ConfigDict(extra="forbid")
    
    feedback_id: int
    from_cluster_id: int
    to_cluster_id: int


class EvidenceCreateRequest(BaseModel):
    """Request to add evidence to an opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str = Field(..., pattern="^(direct_quote|aggregated_statistic|pattern_observation)$")
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    note: Optional[str] = None

class Opportunity(BaseModel):
    """Opportunity entity matching the `opportunities` table."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    product_id: int
    cluster_id: int
    opportunity_score: float = Field(..., ge=20.0, le=100.0)
    frequency_score: int = Field(..., ge=1, le=5)
    severity_score: int = Field(..., ge=1, le=5)
    segment_impact_score: int = Field(..., ge=1, le=5)
    recency_score: int = Field(..., ge=1, le=5)
    business_relevance_score: int = Field(..., ge=1, le=5)
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str] = None
    missing_information: Optional[List[str]] = None
    status: str = Field(..., pattern="^(identified|reviewed|approved|rejected|archived)$")
    created_at: datetime
    updated_at: datetime


class OpportunityEvidence(BaseModel):
    """Evidence linked to an opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    evidence_id: int
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str = Field(..., pattern="^(direct_quote|aggregated_statistic|pattern_observation)$")
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    note: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)


class ClusterMemberResponse(BaseModel):
    """Feedback member in a cluster."""
    feedback_id: int
    similarity_score: float
    is_representative: bool
    feedback_text: str
    source: Optional[str]
    created_at: Optional[str]
    customer_segment: Optional[str]


# Forward reference resolution
ClusterMemberResponse.model_rebuild()