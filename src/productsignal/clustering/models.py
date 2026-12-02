"""
Pydantic models for Problem Clustering.

Defines request/response models for API boundaries and internal domain models
used between clustering components.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass


# ============================================================
# Request/Response Models (API boundaries)
# ============================================================

class ClusteringConfigRequest(BaseModel):
    """Request to run clustering with optional config overrides."""
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., description="Product ID to cluster")
    similarity_threshold: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Override vibe threshold"
    )
    min_cluster_size: Optional[int] = Field(
        default=None, ge=1, description="Override vibe min cluster size"
    )
    max_clusters: Optional[int] = Field(
        default=None, ge=1, description="Override vibe max clusters"
    )
    representative_selection: Optional[str] = Field(
        default=None, pattern="^(centroid|medoid)$", description="Override vibe strategy"
    )
    embedding_batch_size: Optional[int] = Field(
        default=None, ge=1, le=128, description="Override vibe batch size"
    )


class ClusteringResultResponse(BaseModel):
    """Response from clustering run."""
    clusters_created: int
    feedback_clustered: int
    feedback_unclustered: int
    cluster_ids: List[int]
    duration_seconds: float
    metadata: Dict[str, Any]


class ClusterListResponse(BaseModel):
    """Cluster summary for list view."""
    cluster_id: int
    problem_title: str
    problem_description: Optional[str]
    feedback_count: int
    source_distribution: Optional[Dict[str, int]]
    segment_distribution: Optional[Dict[str, int]]
    first_observed_at: Optional[str]  # ISO format
    last_observed_at: Optional[str]
    related_product_areas: Optional[List[str]]
    cluster_confidence: float
    status: str


class ClusterDetailResponse(BaseModel):
    """Cluster with member feedback for detail view."""
    cluster_id: int
    problem_title: str
    problem_description: Optional[str]
    feedback_count: int
    source_distribution: Optional[Dict[str, int]]
    segment_distribution: Optional[Dict[str, int]]
    first_observed_at: Optional[str]
    last_observed_at: Optional[str]
    related_product_areas: Optional[List[str]]
    cluster_confidence: float
    status: str
    members: List["ClusterMemberResponse"]


class ClusterMemberResponse(BaseModel):
    """Feedback member in a cluster."""
    feedback_id: int
    similarity_score: float
    is_representative: bool
    feedback_text: str
    source: Optional[str]
    created_at: Optional[str]
    customer_segment: Optional[str]


class MergeClustersRequest(BaseModel):
    """Request to merge two clusters."""
    source_cluster_id: int
    target_cluster_id: int


class SplitClusterRequest(BaseModel):
    """Request to split a cluster."""
    cluster_id: int
    feedback_ids: List[int] = Field(..., min_length=1)
    new_title: str = Field(..., min_length=1, max_length=80)
    new_description: Optional[str] = Field(default=None, max_length=300)


class MoveFeedbackRequest(BaseModel):
    """Request to move feedback between clusters."""
    feedback_id: int
    from_cluster_id: int
    to_cluster_id: int


# ============================================================
# Internal Domain Models (used by service/repository)
# ============================================================

@dataclass(frozen=True)
class Cluster:
    """Cluster entity matching `clusters` table."""
    cluster_id: int
    product_id: int
    problem_title: str
    problem_description: Optional[str]
    feedback_count: int
    source_distribution: Optional[Dict[str, int]]
    segment_distribution: Optional[Dict[str, int]]
    first_observed_at: Optional[datetime]
    last_observed_at: Optional[datetime]
    related_product_areas: Optional[List[str]]
    cluster_confidence: float
    status: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ClusterFeedback:
    """Cluster-Feedback mapping entity matching `cluster_feedback` table."""
    cluster_id: int
    feedback_id: int
    similarity_score: float
    is_representative: bool
    assigned_at: datetime


class ClusterCreate(BaseModel):
    """Input for creating a new cluster."""
    model_config = ConfigDict(extra="forbid")

    product_id: int
    problem_title: str = Field(..., min_length=1, max_length=80)
    problem_description: Optional[str] = Field(default=None, max_length=300)


class ClusterUpdate(BaseModel):
    """Input for updating a cluster."""
    model_config = ConfigDict(extra="forbid")

    problem_title: Optional[str] = Field(default=None, min_length=1, max_length=80)
    problem_description: Optional[str] = Field(default=None, max_length=300)
    status: Optional[str] = Field(default=None, pattern="^(active|merged|split|archived)$")


class ClusterFeedbackCreate(BaseModel):
    """Input for creating cluster-feedback mapping."""
    model_config = ConfigDict(extra="forbid")

    cluster_id: int
    feedback_id: int
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    is_representative: bool = False


# ============================================================
# Internal Result Models (used between components)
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
    """Result from clustering algorithm."""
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
    """Complete pipeline result."""
    clusters_created: int
    feedback_clustered: int
    feedback_unclustered: int
    cluster_ids: List[int]
    duration_seconds: float
    metadata: Dict[str, Any]


# ============================================================
# Validation Helpers
# ============================================================

def validate_cluster_title(title: str) -> str:
    """Validate and clean cluster title."""
    if not title or not title.strip():
        raise ValueError("Cluster title cannot be empty")
    cleaned = title.strip()
    if len(cleaned) > 80:
        return cleaned[:77] + "..."
    return cleaned


def validate_cluster_description(desc: Optional[str]) -> Optional[str]:
    """Validate and clean cluster description."""
    if desc is None:
        return None
    cleaned = desc.strip()
    if not cleaned:
        return None
    if len(cleaned) > 300:
        return cleaned[:297] + "..."
    return cleaned


def validate_similarity_score(score: float) -> float:
    """Validate similarity score is in [0, 1]."""
    if not 0.0 <= score <= 1.0:
        raise ValueError(f"Similarity score must be in [0, 1], got {score}")
    return score


def validate_cluster_status(status: str) -> str:
    """Validate cluster status."""
    valid = {"active", "merged", "split", "archived"}
    if status not in valid:
        raise ValueError(f"Invalid status '{status}'. Must be one of: {valid}")
    return status


def validate_representative_selection(strategy: str) -> str:
    """Validate representative selection strategy."""
    valid = {"centroid", "medoid"}
    if strategy not in valid:
        raise ValueError(f"Invalid strategy '{strategy}'. Must be one of: {valid}")
    return strategy


class NamingError(Exception):
    """Raised when cluster naming fails."""
    pass


class ClusteringServiceError(Exception):
    """Raised when clustering service operations fail."""
    pass


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""
    pass


class VectorIndexError(Exception):
    """Raised when vector index operations fail."""
    pass


class ClusteringError(Exception):
    """Raised when clustering fails."""
    pass


class RepositoryError(Exception):
    """Raised when repository operations fail."""
    pass


# Forward reference resolution
ClusterDetailResponse.model_rebuild()