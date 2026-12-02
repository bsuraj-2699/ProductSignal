# Contract: ClusteringService

**Feature**: Problem Clustering  
**Protocol**: Python class (orchestration layer)  
**Purpose**: End-to-end clustering pipeline: embed → cluster → name → persist

```python
from typing import Protocol, List, Optional, Dict, Any
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class ClusteringResult:
    """Result of full clustering pipeline."""
    clusters_created: int
    feedback_clustered: int
    feedback_unclustered: int
    cluster_ids: List[int]
    duration_seconds: float
    metadata: Dict[str, Any]

class ClusteringService(Protocol):
    """Contract for the clustering orchestration service."""
    
    def run_clustering(
        self,
        product_id: int,
        similarity_threshold: Optional[float] = None,
        min_cluster_size: Optional[int] = None,
        max_clusters: Optional[int] = None,
        representative_selection: Optional[str] = None,
        embedding_batch_size: Optional[int] = None,
        progress_callback: Optional[callable] = None,
    ) -> ClusteringResult:
        """
        Execute full clustering pipeline for a product.
        
        Pipeline:
        1. Archive existing active clusters for product
        2. Fetch feedback with active classifications
        3. Generate embeddings (with progress updates)
        4. Run clustering algorithm
        5. Generate names for each cluster (LLM)
        6. Persist clusters and assignments
        
        Args:
            product_id: Product to cluster feedback for
            similarity_threshold: Override vibe config threshold
            min_cluster_size: Override vibe config min size
            max_clusters: Override vibe config max clusters
            representative_selection: Override vibe config strategy
            embedding_batch_size: Override vibe config batch size
            progress_callback: Optional callback(progress: float, message: str)
            
        Returns:
            ClusteringResult with counts and metadata
            
        Raises:
            ClusteringServiceError: If pipeline fails
        """
        ...
    
    def get_clusters(self, product_id: int, status: Optional[str] = None) -> List[Dict]:
        """Get clusters for a product (for UI)."""
        ...
    
    def get_cluster_detail(self, cluster_id: int) -> Optional[Dict]:
        """Get cluster with member feedback (for UI drill-down)."""
        ...
    
    def merge_clusters(self, source_id: int, target_id: int) -> Dict:
        """Merge two clusters (UI action)."""
        ...
    
    def split_cluster(self, cluster_id: int, feedback_ids: List[int], 
                      new_title: str, new_description: Optional[str]) -> Dict:
        """Split a cluster (UI action)."""
        ...
    
    def move_feedback(self, feedback_id: int, from_cluster_id: int, 
                      to_cluster_id: int) -> Dict:
        """Move feedback between clusters (UI action)."""
        ...


class ClusteringServiceError(Exception):
    """Raised when clustering service operations fail."""
    pass
```

### Implementation: `ClusteringServiceImpl`

**Location**: `src/productsignal/clustering/service.py`

```python
import time
from typing import List, Optional, Dict, Any, Callable
from pathlib import Path

from productsignal.db.connection import get_connection
from productsignal.config import load_vibe_config, get_active_vibe, ProductVibe
from productsignal.classification.repository import get_repository as get_classification_repo
from productsignal.product_context.repository import get_repository as get_product_repo

from .embeddings import SentenceTransformersEmbeddingProvider
from .similarity import FaissVectorIndex
from .algorithm import ThresholdGraphClustering
from .repository import SqliteClusterRepository
from .naming import LLMClusterNamer
from .models import Cluster, ClusterFeedback

class ClusteringServiceImpl:
    def __init__(
        self,
        db_path: Optional[Path] = None,
        llm_provider=None,  # Injected for testing
    ):
        self.db_path = db_path
        self._llm_provider = llm_provider
        self._vibe: Optional[ProductVibe] = None
        self._product_repo = get_product_repo(db_path)
        self._classification_repo = get_classification_repo(db_path)
        self._cluster_repo = SqliteClusterRepository(db_path)
    
    def _get_vibe(self) -> ProductVibe:
        if self._vibe is None:
            active_product = self._product_repo.get_active_product()
            if not active_product:
                raise ClusteringServiceError("No active product. Set active product first.")
            self._vibe = active_product.vibe
            if not self._vibe:
                raise ClusteringServiceError("Active product has no vibe configuration")
        return self._vibe
    
    def _get_llm_provider(self):
        if self._llm_provider:
            return self._llm_provider
        # Lazy import to avoid circular deps
        from productsignal.llm.ollama import OllamaProvider
        vibe = self._get_vibe()
        return OllamaProvider(
            base_url=vibe.provider.base_url,
            model=vibe.provider.model,
            timeout_seconds=vibe.provider.timeout_seconds,
        )
    
    def run_clustering(
        self,
        product_id: int,
        similarity_threshold: Optional[float] = None,
        min_cluster_size: Optional[int] = None,
        max_clusters: Optional[int] = None,
        representative_selection: Optional[str] = None,
        embedding_batch_size: Optional[int] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> ClusteringResult:
        start_time = time.perf_counter()
        vibe = self._get_vibe()
        
        # Resolve config (params override vibe)
        threshold = similarity_threshold or vibe.clustering.similarity_threshold
        min_size = min_cluster_size or vibe.clustering.min_cluster_size
        max_clust = max_clusters or vibe.clustering.max_clusters
        rep_selection = representative_selection or vibe.clustering.representative_selection
        batch_size = embedding_batch_size or vibe.classification.batch_size
        
        def progress(pct: float, msg: str):
            if progress_callback:
                progress_callback(pct, msg)
        
        # 1. Archive existing active clusters
        progress(0.05, "Archiving existing clusters...")
        archived = self._cluster_repo.archive_active_clusters(product_id)
        
        # 2. Fetch feedback with active classifications
        progress(0.10, "Fetching classified feedback...")
        feedback_data = self._fetch_feedback_for_clustering(product_id)
        if not feedback_data:
            return ClusteringResult(
                clusters_created=0,
                feedback_clustered=0,
                feedback_unclustered=0,
                cluster_ids=[],
                duration_seconds=time.perf_counter() - start_time,
                metadata={"reason": "no_classified_feedback", "archived": archived}
            )
        
        feedback_ids = [f["feedback_id"] for f in feedback_data]
        feedback_texts = [f["feedback_text"] for f in feedback_data]
        
        # 3. Generate embeddings
        progress(0.20, f"Generating embeddings for {len(feedback_texts)} records...")
        embedding_provider = SentenceTransformersEmbeddingProvider(
            model_name=vibe.clustering.embedding_model or "all-MiniLM-L6-v2"
        )
        embeddings = embedding_provider.generate(feedback_texts, batch_size=batch_size)
        
        # 4. Run clustering algorithm
        progress(0.50, "Clustering feedback...")
        clustering_algo = ThresholdGraphClustering()
        cluster_result = clustering_algo.cluster(
            embeddings=embeddings,
            feedback_ids=np.array(feedback_ids, dtype=np.int64),
            similarity_threshold=threshold,
            min_cluster_size=min_size,
            max_clusters=max_clust,
            representative_selection=rep_selection,
        )
        
        if not cluster_result.assignments:
            progress(0.90, "No clusters formed (threshold too high?)")
            return ClusteringResult(
                clusters_created=0,
                feedback_clustered=0,
                feedback_unclustered=len(feedback_ids),
                cluster_ids=[],
                duration_seconds=time.perf_counter() - start_time,
                metadata={
                    "threshold": threshold,
                    "min_size": min_size,
                    "archived": archived,
                    "clustering_metadata": cluster_result.metadata
                }
            )
        
        # 5. Generate names for each cluster
        progress(0.70, f"Naming {len(set(a.cluster_id for a in cluster_result.assignments))} clusters...")
        llm_provider = self._get_llm_provider()
        namer = LLMClusterNamer(llm_provider, vibe)
        
        # Group assignments by cluster
        by_cluster: Dict[int, List[ClusterAssignment]] = {}
        for a in cluster_result.assignments:
            by_cluster.setdefault(a.cluster_id, []).append(a)
        
        cluster_ids = []
        for cid, assignments in sorted(by_cluster.items()):
            # Get representative texts
            rep_ids = [a.feedback_id for a in assignments if a.is_representative]
            rep_texts = [f["feedback_text"] for f in feedback_data if f["feedback_id"] in rep_ids]
            
            # Fallback: if no representative marked, use highest similarity
            if not rep_texts:
                best = max(assignments, key=lambda a: a.similarity_to_centroid)
                rep_texts = [f["feedback_text"] for f in feedback_data if f["feedback_id"] == best.feedback_id]
            
            naming = namer.generate(rep_texts)
            
            # 6. Persist cluster
            similarity_scores = {a.feedback_id: a.similarity_to_centroid for a in assignments}
            representative_ids = [a.feedback_id for a in assignments if a.is_representative]
            
            from .models import ClusterCreate
            create = ClusterCreate(
                product_id=product_id,
                problem_title=naming.problem_title,
                problem_description=naming.problem_description,
            )
            self._cluster_repo.create_cluster(
                create=create,
                member_feedback_ids=[a.feedback_id for a in assignments],
                similarity_scores=similarity_scores,
                representative_ids=representative_ids,
            )
            cluster_ids.append(cid)
        
        progress(1.0, f"Clustering complete: {len(cluster_ids)} clusters created")
        
        return ClusteringResult(
            clusters_created=len(cluster_ids),
            feedback_clustered=len(cluster_result.assignments),
            feedback_unclustered=len(cluster_result.unclustered_feedback_ids),
            cluster_ids=cluster_ids,
            duration_seconds=time.perf_counter() - start_time,
            metadata={
                "threshold": threshold,
                "min_size": min_size,
                "max_clusters": max_clust,
                "archived": archived,
                "clustering_metadata": cluster_result.metadata,
            }
        )
    
    def _fetch_feedback_for_clustering(self, product_id: int) -> List[Dict]:
        """Fetch feedback with active classifications for a product."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute("""
                SELECT f.feedback_id, f.feedback_text, f.source, f.created_at, 
                       f.customer_segment, c.inferred_product_area
                FROM feedback f
                JOIN classifications c ON c.feedback_id = f.feedback_id
                WHERE f.product_id = ? 
                  AND c.classification_status = 'active'
                  AND c.product_id = ?
            """, (product_id, product_id)).fetchall()
            return [dict(row) for row in rows]
    
    def get_clusters(self, product_id: int, status: Optional[str] = None) -> List[Dict]:
        clusters = self._cluster_repo.get_clusters_by_product(product_id, status)
        return [
            {
                "cluster_id": c.cluster_id,
                "problem_title": c.problem_title,
                "problem_description": c.problem_description,
                "feedback_count": c.feedback_count,
                "source_distribution": c.source_distribution,
                "segment_distribution": c.segment_distribution,
                "first_observed_at": c.first_observed_at.isoformat() if c.first_observed_at else None,
                "last_observed_at": c.last_observed_at.isoformat() if c.last_observed_at else None,
                "related_product_areas": c.related_product_areas,
                "cluster_confidence": c.cluster_confidence,
                "status": c.status,
            }
            for c in clusters
        ]
    
    def get_cluster_detail(self, cluster_id: int) -> Optional[Dict]:
        cluster = self._cluster_repo.get_cluster(cluster_id)
        if not cluster:
            return None
        
        members = self._cluster_repo.get_cluster_members(cluster_id)
        return {
            "cluster_id": cluster.cluster_id,
            "problem_title": cluster.problem_title,
            "problem_description": cluster.problem_description,
            "feedback_count": cluster.feedback_count,
            "source_distribution": cluster.source_distribution,
            "segment_distribution": cluster.segment_distribution,
            "first_observed_at": cluster.first_observed_at.isoformat() if cluster.first_observed_at else None,
            "last_observed_at": cluster.last_observed_at.isoformat() if cluster.last_observed_at else None,
            "related_product_areas": cluster.related_product_areas,
            "cluster_confidence": cluster.cluster_confidence,
            "status": cluster.status,
            "members": [
                {
                    "feedback_id": m.feedback_id,
                    "similarity_score": m.similarity_score,
                    "is_representative": m.is_representative,
                    "feedback_text": m.feedback_text,
                    "source": m.source,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                    "customer_segment": m.customer_segment,
                }
                for m in members
            ],
        }
    
    def merge_clusters(self, source_id: int, target_id: int) -> Dict:
        updated = self._cluster_repo.merge_clusters(source_id, target_id)
        return {
            "cluster_id": updated.cluster_id,
            "problem_title": updated.problem_title,
            "feedback_count": updated.feedback_count,
            "status": updated.status,
        }
    
    def split_cluster(self, cluster_id: int, feedback_ids: List[int],
                      new_title: str, new_description: Optional[str]) -> Dict:
        new_cluster = self._cluster_repo.split_cluster(
            cluster_id, feedback_ids, new_title, new_description
        )
        return {
            "new_cluster_id": new_cluster.cluster_id,
            "problem_title": new_cluster.problem_title,
            "feedback_count": new_cluster.feedback_count,
        }
    
    def move_feedback(self, feedback_id: int, from_cluster_id: int, to_cluster_id: int) -> Dict:
        # Get similarity from source cluster
        source_members = self._cluster_repo.get_cluster_members(from_cluster_id)
        sim = next((m.similarity_score for m in source_members if m.feedback_id == feedback_id), 0.0)
        rep = any(m.feedback_id == feedback_id and m.is_representative for m in source_members)
        
        self._cluster_repo.move_feedback(feedback_id, from_cluster_id, to_cluster_id, sim, rep)
        
        return {"success": True}
```

### Test Contract (Fake Service)

**Location**: `tests/unit/test_service.py`

```python
class FakeClusteringService:
    """Fake service for UI integration tests."""
    
    def __init__(self, fixed_result: ClusteringResult = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
        self._clusters: Dict[int, Dict] = {}
        self._next_id = 1
    
    def run_clustering(self, product_id, **kwargs):
        self.recorded_calls.append({"product_id": product_id, "kwargs": kwargs})
        if self._fixed:
            return self._fixed
        # Create fake clusters
        for i in range(3):
            cid = self._next_id
            self._clusters[cid] = {
                "cluster_id": cid,
                "problem_title": f"Cluster {i+1}",
                "problem_description": "Fake cluster",
                "feedback_count": 10,
                "source_distribution": {"email": 10},
                "segment_distribution": {"enterprise": 10},
                "first_observed_at": "2024-01-01T00:00:00",
                "last_observed_at": "2024-01-10T00:00:00",
                "related_product_areas": ["dashboard"],
                "cluster_confidence": 0.85,
                "status": "active",
            }
            self._next_id += 1
        return ClusteringResult(
            clusters_created=3,
            feedback_clustered=30,
            feedback_unclustered=5,
            cluster_ids=[1, 2, 3],
            duration_seconds=1.0,
            metadata={},
        )
    
    def get_clusters(self, product_id, status=None):
        clusters = list(self._clusters.values())
        if status:
            clusters = [c for c in clusters if c["status"] == status]
        return clusters
    
    def get_cluster_detail(self, cluster_id):
        return self._clusters.get(cluster_id)
    
    def merge_clusters(self, source_id, target_id):
        if source_id in self._clusters and target_id in self._clusters:
            # Merge counts
            self._clusters[target_id]["feedback_count"] += self._clusters[source_id]["feedback_count"]
            self._clusters[source_id]["status"] = "merged"
            return self._clusters[target_id]
        return {}
    
    def split_cluster(self, cluster_id, feedback_ids, new_title, new_description):
        if cluster_id in self._clusters:
            cid = self._next_id
            self._clusters[cid] = {
                "cluster_id": cid,
                "problem_title": new_title,
                "problem_description": new_description,
                "feedback_count": len(feedback_ids),
                "source_distribution": {},
                "segment_distribution": {},
                "first_observed_at": None,
                "last_observed_at": None,
                "related_product_areas": [],
                "cluster_confidence": 0.8,
                "status": "active",
            }
            self._clusters[cluster_id]["status"] = "split"
            self._next_id += 1
            return self._clusters[cid]
        return {}
    
    def move_feedback(self, feedback_id, from_cluster_id, to_cluster_id):
        return {"success": True}
```