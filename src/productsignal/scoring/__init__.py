"""
Opportunity Scoring package for ProductSignal.

Deterministic Python implementation of the PRD scoring formula:
- Weighted Score = Sum(dimension_score × dimension_weight)
- Opportunity Score = Weighted Score × 20 (range 20-100)

Each dimension scored 1-5 based on classified feedback and cluster metadata.
"""

from .engine import ScoringEngine
from .models import (
    DimensionScores,
    MissingInformation,
    OpportunityScoringResult,
    ScoringContext,
    ScoringRationale,
    ScoringWeights,
    ClusterFeedbackSummary,
    MIN_DIMENSION_SCORE,
    MAX_DIMENSION_SCORE,
    MIN_OPPORTUNITY_SCORE,
    MAX_OPPORTUNITY_SCORE,
)
from .repository import (
    OpportunityRepository,
    ClusterScoringRepository,
    FakeOpportunityRepository,
)
from .service import (
    ScoringService,
    ScoringServiceResult,
    FakeScoringService,
)

__all__ = [
    "ScoringEngine",
    "DimensionScores",
    "MissingInformation",
    "OpportunityScoringResult",
    "ScoringContext",
    "ScoringRationale",
    "ScoringWeights",
    "ClusterFeedbackSummary",
    "MIN_DIMENSION_SCORE",
    "MAX_DIMENSION_SCORE",
    "MIN_OPPORTUNITY_SCORE",
    "MAX_OPPORTUNITY_SCORE",
    "OpportunityRepository",
    "ClusterScoringRepository",
    "FakeOpportunityRepository",
    "ScoringService",
    "ScoringServiceResult",
    "FakeScoringService",
]