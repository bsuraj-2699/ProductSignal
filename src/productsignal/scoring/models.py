"""
Pydantic models for Opportunity Scoring.

Contains request/response models and internal domain models for the scoring engine.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field, field_validator


# Dimension score range constants
MIN_DIMENSION_SCORE = 1
MAX_DIMENSION_SCORE = 5
MIN_OPPORTUNITY_SCORE = 20.0
MAX_OPPORTUNITY_SCORE = 100.0


class ScoringWeights(BaseModel):
    """Weights for each scoring dimension (must sum to 1.0)."""
    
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


class DimensionScores(BaseModel):
    """Individual dimension scores (1-5 each)."""
    
    frequency: int = Field(..., ge=MIN_DIMENSION_SCORE, le=MAX_DIMENSION_SCORE)
    severity: int = Field(..., ge=MIN_DIMENSION_SCORE, le=MAX_DIMENSION_SCORE)
    segment_impact: int = Field(..., ge=MIN_DIMENSION_SCORE, le=MAX_DIMENSION_SCORE)
    recency: int = Field(..., ge=MIN_DIMENSION_SCORE, le=MAX_DIMENSION_SCORE)
    business_relevance: int = Field(..., ge=MIN_DIMENSION_SCORE, le=MAX_DIMENSION_SCORE)


class ScoringRationale(BaseModel):
    """Rationale for each dimension score."""
    
    frequency: str
    severity: str
    segment_impact: str
    recency: str
    business_relevance: str


class MissingInformation(BaseModel):
    """Missing information that affects scoring confidence."""
    
    dimension: str
    detail: str
    impact: Literal["low", "medium", "high"]


class OpportunityScoringResult(BaseModel):
    """Complete scoring result for an opportunity."""
    
    opportunity_id: Optional[int] = None
    cluster_id: int
    product_id: int
    dimension_scores: DimensionScores
    scoring_weights: ScoringWeights
    weighted_score: float = Field(..., ge=0.0, le=5.0)
    opportunity_score: float = Field(..., ge=MIN_OPPORTUNITY_SCORE, le=MAX_OPPORTUNITY_SCORE)
    rationale: ScoringRationale
    missing_information: List[MissingInformation] = Field(default_factory=list)
    calculated_at: datetime = Field(default_factory=datetime.utcnow)


@dataclass
class ClusterFeedbackSummary:
    """Aggregated feedback statistics for a cluster."""
    
    cluster_id: int
    product_id: int
    feedback_count: int
    category_distribution: Dict[str, int]
    severity_distribution: Dict[str, int]
    sentiment_distribution: Dict[str, int]
    segment_distribution: Dict[str, int]
    date_range: Dict[str, datetime]  # min_date, max_date
    avg_confidence: float
    source_distribution: Dict[str, int]
    evidence_quotes: List[str] = field(default_factory=list)


@dataclass
class ScoringContext:
    """Context needed for scoring calculations."""
    
    cluster_summary: ClusterFeedbackSummary
    product_context: Optional[Any] = None  # ProductContext from product_context.repository
    vibe: Optional[Any] = None  # ProductVibe from config
    weights: Optional[ScoringWeights] = None