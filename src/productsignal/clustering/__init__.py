"""
Problem Clustering package for ProductSignal.

Provides semantic clustering of customer feedback into recurring problem themes.
"""

from .models import (
    ClusteringConfigRequest,
    ClusteringResultResponse,
    ClusterListResponse,
    ClusterDetailResponse,
    ClusterMemberResponse,
    MergeClustersRequest,
    SplitClusterRequest,
    MoveFeedbackRequest,
    ClusterCreate,
    ClusterUpdate,
    ClusterFeedbackCreate,
    ClusterAssignment,
    ClusterResult,
    ClusterNamingResult,
    ClusteringPipelineResult,
)

from .embeddings import (
    EmbeddingProvider,
    EmbeddingError,
    SentenceTransformersEmbeddingProvider,
    FakeEmbeddingProvider,
)

from .similarity import (
    VectorIndex,
    VectorIndexError,
    FaissVectorIndex,
    FakeVectorIndex,
)

from .algorithm import (
    ClusteringAlgorithm,
    ClusteringError,
    ThresholdGraphClustering,
    FakeClusteringAlgorithm,
    ClusterAssignment,
    ClusterResult,
)

from .repository import (
    RepositoryError,
    SqliteClusterRepository,
    FakeClusterRepository,
    Cluster,
    ClusterFeedback,
)

from .naming import (
    NamingError,
    LLMClusterNamer,
    FakeClusterNamer,
    ClusterNamingResult,
)

from .service import (
    ClusteringServiceError,
    ClusteringServiceImpl,
    FakeClusteringService,
)

__all__ = [
    # Models
    "ClusteringConfigRequest",
    "ClusteringResultResponse",
    "ClusterListResponse",
    "ClusterDetailResponse",
    "ClusterMemberResponse",
    "MergeClustersRequest",
    "SplitClusterRequest",
    "MoveFeedbackRequest",
    "ClusterCreate",
    "ClusterUpdate",
    "ClusterFeedbackCreate",
    "ClusterAssignment",
    "ClusterResult",
    "ClusterNamingResult",
    "ClusteringPipelineResult",
    # Embeddings
    "EmbeddingProvider",
    "EmbeddingError",
    "SentenceTransformersEmbeddingProvider",
    "FakeEmbeddingProvider",
    # Similarity
    "VectorIndex",
    "VectorIndexError",
    "FaissVectorIndex",
    "FakeVectorIndex",
    # Algorithm
    "ClusteringAlgorithm",
    "ClusteringError",
    "ThresholdGraphClustering",
    "FakeClusteringAlgorithm",
    # Repository
    "RepositoryError",
    "SqliteClusterRepository",
    "FakeClusterRepository",
    "Cluster",
    "ClusterFeedback",
    # Naming
    "NamingError",
    "LLMClusterNamer",
    "FakeClusterNamer",
    "ClusterNamingResult",
    # Service
    "ClusteringServiceError",
    "ClusteringServiceImpl",
    "FakeClusteringService",
]