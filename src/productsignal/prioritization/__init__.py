"""
Prioritization package for ProductSignal.

Provides opportunity scoring and prioritization functionality.
"""

from .models import (
    ScoringRunRequest,
    ScoringRunResponse,
    OpportunityListResponse,
    OpportunityDetailResponse,
    OpportunityReviewRequest,
    EvidenceCreateRequest,
    OpportunityScore,
    ScoringResult,
    ScoringRunResult,
    DimensionScore,
    DimensionRecommendation,
    ScoreAdvisorResult,
    OpportunityScore,
    ScoringResult,
    ScoringRunResult,
    validate_dimension_score,
    validate_opportunity_score,
    validate_scoring_weights,
    validate_opportunity_status,
    validate_evidence_type,
    validate_relevance_score,
)

from .dimensions import (
    DimensionCalculator,
    DimensionCalculationError,
    FrequencyCalculator,
    SeverityCalculator,
    SegmentImpactCalculator,
    RecencyCalculator,
    BusinessRelevanceCalculator,
    FakeDimensionCalculator,
)

from .advisor import (
    LLMScoreAdvisor,
    LLMAdvisorError,
    LLMScoreAdvisorImpl,
    FakeScoreAdvisor,
    DimensionRecommendation,
    ScoreAdvisorResult,
)

from .engine import (
    ScoringError,
    PrioritizationEngine,
    PrioritizationEngineImpl,
    FakePrioritizationEngine,
    ClusterAssignment,
    ClusterResult,
    ScoringResult,
)

from .repository import (
    RepositoryError,
    SqliteOpportunityRepository,
    FakeOpportunityRepository,
    Opportunity,
    OpportunityEvidence,
)

from .service import (
    PrioritizationServiceError,
    PrioritizationServiceImpl,
    FakePrioritizationService,
    ScoringRunResult,
    OpportunityListResponse,
    OpportunityDetailResponse,
    MergeClustersRequest,
    SplitClusterRequest,
    MoveFeedbackRequest,
)

__all__ = [
    # Models
    "ScoringRunRequest",
    "ScoringRunResponse",
    "OpportunityListResponse",
    "OpportunityDetailResponse",
    "OpportunityReviewRequest",
    "EvidenceCreateRequest",
    "OpportunityScore",
    "ScoringResult",
    "ScoringRunResult",
    "DimensionScore",
    "DimensionRecommendation",
    "ScoreAdvisorResult",
    "OpportunityScore",
    "ScoringResult",
    "ScoringRunResult",
    "validate_dimension_score",
    "validate_opportunity_score",
    "validate_scoring_weights",
    "validate_opportunity_status",
    "validate_evidence_type",
    "validate_relevance_score",
    # Dimensions
    "DimensionCalculator",
    "DimensionCalculationError",
    "FrequencyCalculator",
    "SeverityCalculator",
    "SegmentImpactCalculator",
    "RecencyCalculator",
    "BusinessRelevanceCalculator",
    "FakeDimensionCalculator",
    # Advisor
    "LLMScoreAdvisor",
    "LLMAdvisorError",
    "LLMScoreAdvisorImpl",
    "FakeScoreAdvisor",
    "ScoreAdvisorResult",
    "DimensionRecommendation",
    # Engine
    "ScoringError",
    "PrioritizationEngine",
    "PrioritizationEngineImpl",
    "FakePrioritizationEngine",
    "ClusterAssignment",
    "ClusterResult",
    "ScoringResult",
    # Repository
    "RepositoryError",
    "SqliteOpportunityRepository",
    "FakeOpportunityRepository",
    "Opportunity",
    "OpportunityEvidence",
    # Service
    "PrioritizationServiceError",
    "PrioritizationServiceImpl",
    "FakePrioritizationService",
    "ScoringRunResult",
    "OpportunityListResponse",
    "OpportunityDetailResponse",
    "ClusterMemberResponse",
    "MergeClustersRequest",
    "SplitClusterRequest",
    "MoveFeedbackRequest",
    "OpportunityReviewRequest",
    "EvidenceCreateRequest",
]