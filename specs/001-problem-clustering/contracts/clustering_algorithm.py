# Contract: ClusteringAlgorithm

**Feature**: Problem Clustering  
**Protocol**: Python typing.Protocol  
**Purpose**: Abstract clustering logic for testability and algorithm swapping

```python
from typing import Protocol, List, Optional, Dict, Any
import numpy as np
from numpy.typing import NDArray
from dataclasses import dataclass

@dataclass(frozen=True)
class ClusterAssignment:
    """Result of clustering one feedback record."""
    feedback_id: int
    cluster_id: int
    similarity_to_centroid: float  # 0.0-1.0
    is_representative: bool

@dataclass(frozen=True)
class ClusterResult:
    """Complete clustering result."""
    assignments: List[ClusterAssignment]
    cluster_centroids: Dict[int, NDArray[np.float32]]  # cluster_id -> centroid vector
    unclustered_feedback_ids: List[int]
    metadata: Dict[str, Any]  # e.g., {"n_clusters": 12, "threshold": 0.75}

class ClusteringAlgorithm(Protocol):
    """Contract for clustering feedback embeddings."""
    
    def cluster(
        self,
        embeddings: NDArray[np.float32],           # (n, dim) L2-normalized
        feedback_ids: NDArray[np.int64],           # (n,) corresponding feedback IDs
        similarity_threshold: float,               # 0.0-1.0, edge threshold
        min_cluster_size: int = 2,                 # minimum feedback per cluster
        max_clusters: int = 50,                    # maximum clusters to produce
        representative_selection: str = "centroid" # "centroid" | "medoid"
    ) -> ClusterResult:
        """
        Cluster embeddings using similarity threshold graph.
        
        Algorithm:
        1. Build k-NN graph (FAISS search) for efficiency
        2. Create edges where similarity >= threshold
        3. Find connected components = initial clusters
        4. Filter components < min_cluster_size → unclustered
        5. If components > max_clusters: merge lowest-confidence
        6. Compute centroid per cluster (mean of member embeddings, re-normalized)
        7. Select representative (closest to centroid)
        8. Return assignments with similarity scores
        
        Args:
            embeddings: L2-normalized embedding vectors
            feedback_ids: Corresponding feedback IDs
            similarity_threshold: Minimum cosine similarity for edge
            min_cluster_size: Drop clusters smaller than this
            max_clusters: Merge clusters down to this limit
            representative_selection: "centroid" (closest to mean) or "medoid" (closest to all)
            
        Returns:
            ClusterResult with assignments, centroids, unclustered IDs, metadata
            
        Raises:
            ClusteringError: If clustering fails (invalid params, empty input, etc.)
        """
        ...


class ClusteringError(Exception):
    """Raised when clustering fails."""
    pass
```

### Implementation: `ThresholdGraphClustering`

**Location**: `src/productsignal/clustering/algorithm.py`

```python
import numpy as np
from numpy.typing import NDArray
from scipy.sparse.csgraph import connected_components
from scipy.sparse import csr_matrix
from collections import defaultdict
import faiss

class ThresholdGraphClustering:
    """Threshold-based graph clustering using connected components."""
    
    def __init__(self, knn_k: int = 50):
        """
        Args:
            knn_k: Number of nearest neighbors to consider for graph edges.
                   Should be >= max_clusters to ensure connectivity.
        """
        if knn_k <= 0:
            raise ClusteringError("knn_k must be positive")
        self._knn_k = knn_k
    
    def cluster(
        self,
        embeddings: NDArray[np.float32],
        feedback_ids: NDArray[np.int64],
        similarity_threshold: float,
        min_cluster_size: int = 2,
        max_clusters: int = 50,
        representative_selection: str = "centroid"
    ) -> ClusterResult:
        n = len(embeddings)
        if n == 0:
            return ClusterResult(
                assignments=[],
                cluster_centroids={},
                unclustered_feedback_ids=feedback_ids.tolist(),
                metadata={"n_clusters": 0, "threshold": similarity_threshold}
            )
        
        if not (0.0 <= similarity_threshold <= 1.0):
            raise ClusteringError(f"similarity_threshold must be in [0, 1], got {similarity_threshold}")
        if min_cluster_size < 1:
            raise ClusteringError(f"min_cluster_size must be >= 1, got {min_cluster_size}")
        if max_clusters < 1:
            raise ClusteringError(f"max_clusters must be >= 1, got {max_clusters}")
        if representative_selection not in ("centroid", "medoid"):
            raise ClusteringError(f"representative_selection must be 'centroid' or 'medoid', got {representative_selection}")
        
        # 1. Build k-NN graph using FAISS
        index = faiss.IndexFlatIP(embeddings.shape[1])
        index.add(embeddings)
        k = min(self._knn_k, n)
        similarities, indices = index.search(embeddings, k)
        
        # 2. Build sparse adjacency matrix (edges where similarity >= threshold)
        rows, cols, data = [], [], []
        for i in range(n):
            for j, (sim, idx) in enumerate(zip(similarities[i], indices[i])):
                if idx == -1 or idx == i:
                    continue
                if sim >= similarity_threshold:
                    rows.append(i)
                    cols.append(idx)
                    data.append(1.0)  # Unweighted for connected components
        
        if not rows:
            # No edges meet threshold
            return ClusterResult(
                assignments=[],
                cluster_centroids={},
                unclustered_feedback_ids=feedback_ids.tolist(),
                metadata={"n_clusters": 0, "threshold": similarity_threshold}
            )
        
        # 3. Find connected components
        adj = csr_matrix((data, (rows, cols)), shape=(n, n))
        n_components, labels = connected_components(adj, directed=False, connection="weak")
        
        # 4. Group by component
        component_members = defaultdict(list)
        for i, label in enumerate(labels):
            component_members[label].append(i)
        
        # 5. Filter by min_cluster_size
        valid_components = {
            label: members for label, members in component_members.items()
            if len(members) >= min_cluster_size
        }
        
        if not valid_components:
            return ClusterResult(
                assignments=[],
                cluster_centroids={},
                unclustered_feedback_ids=feedback_ids.tolist(),
                metadata={"n_clusters": 0, "threshold": similarity_threshold}
            )
        
        # 6. If too many clusters, merge smallest (by confidence)
        if len(valid_components) > max_clusters:
            valid_components = self._merge_smallest_clusters(
                valid_components, embeddings, max_clusters
            )
        
        # 7. Compute centroids and assignments
        assignments = []
        cluster_centroids = {}
        cluster_id = 1  # 1-based cluster IDs
        
        for members in valid_components.values():
            member_embeddings = embeddings[members]
            centroid = member_embeddings.mean(axis=0)
            # Re-normalize centroid
            centroid_norm = np.linalg.norm(centroid)
            if centroid_norm > 0:
                centroid = centroid / centroid_norm
            
            # Similarity of each member to centroid
            member_sims = (member_embeddings @ centroid).astype(np.float32)
            
            # Select representative
            if representative_selection == "centroid":
                rep_idx = int(np.argmax(member_sims))
            else:  # medoid - member with highest mean similarity to others
                pairwise = member_embeddings @ member_embeddings.T
                np.fill_diagonal(pairwise, -1)
                rep_idx = int(np.argmax(pairwise.mean(axis=1)))
            
            for local_idx, global_idx in enumerate(members):
                assignments.append(ClusterAssignment(
                    feedback_id=int(feedback_ids[global_idx]),
                    cluster_id=cluster_id,
                    similarity_to_centroid=float(member_sims[local_idx]),
                    is_representative=(local_idx == rep_idx)
                ))
            
            cluster_centroids[cluster_id] = centroid.astype(np.float32)
            cluster_id += 1
        
        # Unclustered = those not in valid components
        clustered_indices = {i for members in valid_components.values() for i in members}
        unclustered = [int(feedback_ids[i]) for i in range(n) if i not in clustered_indices]
        
        return ClusterResult(
            assignments=assignments,
            cluster_centroids=cluster_centroids,
            unclustered_feedback_ids=unclustered,
            metadata={
                "n_clusters": len(valid_components),
                "threshold": similarity_threshold,
                "min_cluster_size": min_cluster_size,
                "max_clusters": max_clusters,
            }
        )
    
    def _merge_smallest_clusters(
        self,
        components: Dict[int, List[int]],
        embeddings: NDArray[np.float32],
        target_count: int
    ) -> Dict[int, List[int]]:
        """Merge smallest clusters until count <= target_count."""
        # Compute confidence (mean intra-cluster similarity) for each
        confidences = {}
        for label, members in components.items():
            if len(members) < 2:
                confidences[label] = 0.0
                continue
            member_embs = embeddings[members]
            pairwise = member_embs @ member_embs.T
            # Mean of upper triangle (excluding diagonal)
            n = len(members)
            mask = np.triu_indices(n, k=1)
            confidences[label] = float(pairwise[mask].mean())
        
        # Sort by confidence ascending (lowest first)
        sorted_labels = sorted(components.keys(), key=lambda l: confidences[l])
        
        # Merge lowest-confidence into next-lowest until target reached
        while len(components) > target_count:
            if len(sorted_labels) < 2:
                break
            # Remove lowest confidence cluster, merge its members into next
            victim = sorted_labels[0]
            survivor = sorted_labels[1]
            components[survivor].extend(components[victim])
            del components[victim]
            sorted_labels = sorted_labels[1:]
            # Recompute confidence for merged cluster
            members = components[survivor]
            member_embs = embeddings[members]
            pairwise = member_embs @ member_embs.T
            n = len(members)
            mask = np.triu_indices(n, k=1)
            confidences[survivor] = float(pairwise[mask].mean()) if n >= 2 else 0.0
            # Re-sort
            sorted_labels = sorted(components.keys(), key=lambda l: confidences[l])
        
        return components
```

### Test Contract (Deterministic Fake)

**Location**: `tests/unit/test_algorithm.py`

```python
class FakeClusteringAlgorithm:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: ClusterResult = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    def cluster(self, embeddings, feedback_ids, similarity_threshold, 
                min_cluster_size=2, max_clusters=50, representative_selection="centroid"):
        self.recorded_calls.append({
            "n_embeddings": len(embeddings),
            "threshold": similarity_threshold,
            "min_size": min_cluster_size,
            "max_clusters": max_clusters,
        })
        if self._fixed:
            return self._fixed
        
        # Default: each feedback in its own cluster (if min_size=1) or all unclustered
        if min_cluster_size == 1:
            assignments = [
                ClusterAssignment(
                    feedback_id=int(fid),
                    cluster_id=i+1,
                    similarity_to_centroid=1.0,
                    is_representative=True
                )
                for i, fid in enumerate(feedback_ids)
            ]
            centroids = {i+1: emb for i, emb in enumerate(embeddings)}
            return ClusterResult(
                assignments=assignments,
                cluster_centroids=centroids,
                unclustered_feedback_ids=[],
                metadata={"n_clusters": len(feedback_ids)}
            )
        else:
            return ClusterResult(
                assignments=[],
                cluster_centroids={},
                unclustered_feedback_ids=feedback_ids.tolist(),
                metadata={"n_clusters": 0}
            )
```