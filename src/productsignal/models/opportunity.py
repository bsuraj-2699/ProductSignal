"""
Opportunity data models for ProductSignal.

Defines the structure for opportunities and opportunity evidence.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
import json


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


class OpportunityEvidenceCreate(BaseModel):
    """Input for creating opportunity evidence."""
    model_config = ConfigDict(extra="forbid")
    
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str = Field(..., pattern="^(direct_quote|aggregated_statistic|pattern_observation)$")
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    note: Optional[str] = None


class OpportunityEvidence(BaseModel):
    """Evidence linked to an opportunity."""
    model_config = ConfigDict(extra="forbid")
    
    evidence_id: int
    opportunity_id: int
    feedback_id: Optional[int] = None
    evidence_type: str
    relevance_score: float
    note: Optional[str]
    created_at: datetime