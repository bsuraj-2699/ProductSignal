# Contract: ClusterRepository

**Feature**: Problem Clustering  
**Protocol**: Python class (repository pattern)  
**Purpose**: CRUD operations for clusters and cluster-feedback mappings

```python
from typing import Protocol, List, Optional, Dict, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

@dataclass(frozen=True)
class Cluster:
    """Cluster entity matching `clusters` table."""
    cluster_id: int
    product_id: int
    problem_title: str
    problem_description: Optional[str]
    feedback_count: int
    source_distribution: Optional[Dict[str, int]]      # JSON in DB
    segment_distribution: Optional[Dict[str, int]]     # JSON in DB
    first_observed_at: Optional[datetime]
    last_observed_at: Optional[datetime]
    related_product_areas: Optional[List[str]]         # JSON in DB
    cluster_confidence: float
    status: str  # 'active', 'merged', 'split', 'archived'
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

@dataclass(frozen=True)
class ClusterCreate:
    """Input for creating a new cluster."""
    product_id: int
    problem_title: str
    problem_description: Optional[str]
    # feedback_count, distributions, dates, confidence computed from members

@dataclass(frozen=True)
class ClusterUpdate:
    """Input for updating an existing cluster."""
    problem_title: Optional[str] = None
    problem_description: Optional[str] = None
    status: Optional[str] = None
    # Other fields recomputed from members

class ClusterRepository(Protocol):
    """Contract for cluster persistence operations."""
    
    def create_cluster(self, create: ClusterCreate, member_feedback_ids: List[int], 
                       similarity_scores: Dict[int, float], representative_ids: List[int]) -> Cluster:
        """
        Create a new cluster with member assignments.
        
        Args:
            create: Cluster metadata
            member_feedback_ids: List of feedback IDs in this cluster
            similarity_scores: {feedback_id: similarity_to_centroid}
            representative_ids: Subset of member_feedback_ids marked as representative
            
        Returns:
            Created Cluster with assigned cluster_id
            
        Raises:
            RepositoryError: If DB operation fails
        """
        ...
    
    def get_cluster(self, cluster_id: int) -> Optional[Cluster]:
        """Get cluster by ID."""
        ...
    
    def get_clusters_by_product(self, product_id: int, status: Optional[str] = None) -> List[Cluster]:
        """Get all clusters for a product, optionally filtered by status."""
        ...
    
    def get_active_clusters(self, product_id: int) -> List[Cluster]:
        """Get all active clusters for a product."""
        ...
    
    def update_cluster(self, cluster_id: int, update: ClusterUpdate) -> Optional[Cluster]:
        """Update cluster metadata."""
        ...
    
    def delete_cluster(self, cluster_id: int) -> bool:
        """Delete cluster (cascades to cluster_feedback)."""
        ...
    
    def merge_clusters(self, source_id: int, target_id: int) -> Cluster:
        """
        Merge source cluster into target.
        
        - Reassign all source cluster_feedback rows to target
        - Update target cluster metadata (recompute counts, distributions, dates)
        - Set source cluster status = 'merged'
        - Return updated target cluster
        
        Raises:
            RepositoryError: If either cluster not found or same cluster
        """
        ...
    
    def split_cluster(self, cluster_id: int, feedback_ids_to_move: List[int], 
                      new_title: str, new_description: Optional[str]) -> Cluster:
        """
        Split a cluster by moving feedback to a new cluster.
        
        - Create new cluster with given title/description
        - Move specified cluster_feedback rows to new cluster
        - Recompute metadata for both clusters
        - Set original cluster status = 'split'
        - Return new cluster
        
        Raises:
            RepositoryError: If cluster not found or invalid feedback IDs
        """
        ...
    
    def move_feedback(self, feedback_id: int, from_cluster_id: int, to_cluster_id: int, 
                      similarity_score: float, is_representative: bool) -> None:
        """
        Move a single feedback record between clusters.
        
        - Delete from source cluster_feedback
        - Insert into target cluster_feedback
        - Recompute metadata for both clusters
        
        Raises:
            RepositoryError: If clusters/feedback not found
        """
        ...
    
    def get_cluster_members(self, cluster_id: int) -> List[ClusterFeedback]:
        """Get all feedback assignments for a cluster."""
        ...
    
    def get_representative_feedback(self, cluster_id: int) -> List[int]:
        """Get feedback IDs marked as representative for a cluster."""
        ...
    
    def archive_active_clusters(self, product_id: int) -> int:
        """
        Archive all active clusters for a product (status='active' → 'archived').
        
        Returns:
            Number of clusters archived
        """
        ...
    
    def recompute_cluster_metadata(self, cluster_id: int) -> Cluster:
        """
        Recompute cluster metadata from current cluster_feedback members.
        
        Updates: feedback_count, source_distribution, segment_distribution,
                 first_observed_at, last_observed_at, related_product_areas,
                 cluster_confidence
                 
        Returns:
            Updated Cluster
        """
        ...


class RepositoryError(Exception):
    """Raised when repository operations fail."""
    pass
```

### Implementation: `SqliteClusterRepository`

**Location**: `src/productsignal/clustering/repository.py`

```python
import json
import sqlite3
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

from ...db.connection import get_connection, execute_query, execute_write
from ..models import Cluster, ClusterFeedback, ClusterCreate, ClusterUpdate, ClusterCreate, ClusterUpdate

class SqliteClusterRepository:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path
    
    def create_cluster(self, create: ClusterCreate, member_feedback_ids: List[int],
                       similarity_scores: Dict[int, float], representative_ids: List[int]) -> Cluster:
        with get_connection(self.db_path) as conn:
            # Insert cluster (metadata computed from members below)
            cursor = conn.execute("""
                INSERT INTO clusters (
                    product_id, problem_title, problem_description,
                    feedback_count, source_distribution, segment_distribution,
                    first_observed_at, last_observed_at, related_product_areas,
                    cluster_confidence, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
            """, (
                create.product_id,
                create.problem_title,
                create.problem_description,
                len(member_feedback_ids),
                None,  # Computed below
                None,
                None,
                None,
                None,
                None,  # Confidence computed below
            ))
            cluster_id = cursor.lastrowid
            
            # Insert cluster_feedback rows
            for fid in member_feedback_ids:
                conn.execute("""
                    INSERT INTO cluster_feedback (cluster_id, feedback_id, similarity_score, is_representative)
                    VALUES (?, ?, ?, ?)
                """, (
                    cluster_id,
                    fid,
                    similarity_scores.get(fid, 0.0),
                    fid in representative_ids,
                ))
            
            # Recompute metadata from members
            conn.commit()
            return self.recompute_cluster_metadata(cluster_id)
    
    def get_cluster(self, cluster_id: int) -> Optional[Cluster]:
        row = execute_query(
            "SELECT * FROM clusters WHERE cluster_id = ?", 
            (cluster_id,), self.db_path, fetch="one"
        )
        if not row:
            return None
        return self._row_to_cluster(row)
    
    def get_clusters_by_product(self, product_id: int, status: Optional[str] = None) -> List[Cluster]:
        if status:
            rows = execute_query(
                "SELECT * FROM clusters WHERE product_id = ? AND status = ? ORDER BY feedback_count DESC",
                (product_id, status), self.db_path, fetch="all"
            )
        else:
            rows = execute_query(
                "SELECT * FROM clusters WHERE product_id = ? ORDER BY feedback_count DESC",
                (product_id,), self.db_path, fetch="all"
            )
        return [self._row_to_cluster(row) for row in rows]
    
    def get_active_clusters(self, product_id: int) -> List[Cluster]:
        return self.get_clusters_by_product(product_id, status="active")
    
    def update_cluster(self, cluster_id: int, update: ClusterUpdate) -> Optional[Cluster]:
        fields, params = [], []
        if update.problem_title is not None:
            fields.append("problem_title = ?")
            params.append(update.problem_title)
        if update.problem_description is not None:
            fields.append("problem_description = ?")
            params.append(update.problem_description)
        if update.status is not None:
            fields.append("status = ?")
            params.append(update.status)
        
        if not fields:
            return self.get_cluster(cluster_id)
        
        params.append(cluster_id)
        execute_write(
            f"UPDATE clusters SET {', '.join(fields)} WHERE cluster_id = ?",
            tuple(params), self.db_path
        )
        return self.get_cluster(cluster_id)
    
    def delete_cluster(self, cluster_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM clusters WHERE cluster_id = ?", (cluster_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    def merge_clusters(self, source_id: int, target_id: int) -> Cluster:
        if source_id == target_id:
            raise RepositoryError("Cannot merge cluster into itself")
        
        with get_connection(self.db_path) as conn:
            # Reassign cluster_feedback
            conn.execute(
                "UPDATE cluster_feedback SET cluster_id = ? WHERE cluster_id = ?",
                (target_id, source_id)
            )
            # Archive source
            conn.execute(
                "UPDATE clusters SET status = 'merged' WHERE cluster_id = ?",
                (source_id,)
            )
            conn.commit()
        
        # Recompute target metadata
        return self.recompute_cluster_metadata(target_id)
    
    def split_cluster(self, cluster_id: int, feedback_ids_to_move: List[int],
                      new_title: str, new_description: Optional[str]) -> Cluster:
        with get_connection(self.db_path) as conn:
            # Create new cluster
            cursor = conn.execute("""
                INSERT INTO clusters (product_id, problem_title, problem_description, status)
                SELECT product_id, ?, ?, 'active' FROM clusters WHERE cluster_id = ?
            """, (new_title, new_description, cluster_id))
            new_cluster_id = cursor.lastrowid
            
            # Move feedback
            placeholders = ",".join("?" * len(feedback_ids_to_move))
            conn.execute(
                f"UPDATE cluster_feedback SET cluster_id = ? WHERE cluster_id = ? AND feedback_id IN ({placeholders})",
                (new_cluster_id, cluster_id, *feedback_ids_to_move)
            )
            
            # Mark original as split
            conn.execute(
                "UPDATE clusters SET status = 'split' WHERE cluster_id = ?",
                (cluster_id,)
            )
            conn.commit()
        
        # Recompute both
        self.recompute_cluster_metadata(cluster_id)
        return self.recompute_cluster_metadata(new_cluster_id)
    
    def move_feedback(self, feedback_id: int, from_cluster_id: int, to_cluster_id: int,
                      similarity_score: float, is_representative: bool) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "DELETE FROM cluster_feedback WHERE cluster_id = ? AND feedback_id = ?",
                (from_cluster_id, feedback_id)
            )
            conn.execute("""
                INSERT INTO cluster_feedback (cluster_id, feedback_id, similarity_score, is_representative)
                VALUES (?, ?, ?, ?)
            """, (to_cluster_id, feedback_id, similarity_score, is_representative))
            conn.commit()
        
        self.recompute_cluster_metadata(from_cluster_id)
        self.recompute_cluster_metadata(to_cluster_id)
    
    def get_cluster_members(self, cluster_id: int) -> List[ClusterFeedback]:
        rows = execute_query("""
            SELECT cf.*, f.feedback_text, f.source, f.created_at, f.customer_segment
            FROM cluster_feedback cf
            JOIN feedback f ON f.feedback_id = cf.feedback_id
            WHERE cf.cluster_id = ?
            ORDER BY cf.is_representative DESC, cf.similarity_score DESC
        """, (cluster_id,), self.db_path, fetch="all")
        return [self._row_to_cluster_feedback(row) for row in rows]
    
    def get_representative_feedback(self, cluster_id: int) -> List[int]:
        rows = execute_query("""
            SELECT feedback_id FROM cluster_feedback 
            WHERE cluster_id = ? AND is_representative = 1
        """, (cluster_id,), self.db_path, fetch="all")
        return [row["feedback_id"] for row in rows]
    
    def archive_active_clusters(self, product_id: int) -> int:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("""
                UPDATE clusters SET status = 'archived' 
                WHERE product_id = ? AND status = 'active'
            """, (product_id,))
            conn.commit()
            return cursor.rowcount
    
    def recompute_cluster_metadata(self, cluster_id: int) -> Cluster:
        with get_connection(self.db_path) as conn:
            # Get member feedback with details
            members = conn.execute("""
                SELECT f.feedback_id, f.source, f.created_at, f.customer_segment,
                       c.inferred_product_area, cf.similarity_score, cf.is_representative
                FROM cluster_feedback cf
                JOIN feedback f ON f.feedback_id = cf.feedback_id
                LEFT JOIN classifications c ON c.feedback_id = f.feedback_id AND c.classification_status = 'active'
                WHERE cf.cluster_id = ?
            """, (cluster_id,)).fetchall()
            
            if not members:
                # Empty cluster - delete or return minimal
                return self.get_cluster(cluster_id)
            
            feedback_count = len(members)
            source_dist = {}
            segment_dist = {}
            product_areas = set()
            first_obs = None
            last_obs = None
            similarity_sum = 0.0
            
            for m in members:
                # Source distribution
                src = m["source"] or "unknown"
                source_dist[src] = source_dist.get(src, 0) + 1
                
                # Segment distribution
                seg = m["customer_segment"] or "unknown"
                segment_dist[seg] = segment_dist.get(seg, 0) + 1
                
                # Product areas
                if m["inferred_product_area"]:
                    product_areas.add(m["inferred_product_area"])
                
                # Dates
                created = m["created_at"]
                if created:
                    dt = datetime.fromisoformat(created) if isinstance(created, str) else created
                    if first_obs is None or dt < first_obs:
                        first_obs = dt
                    if last_obs is None or dt > last_obs:
                        last_obs = dt
                
                # Confidence
                similarity_sum += m["similarity_score"] or 0.0
            
            cluster_confidence = similarity_sum / feedback_count if feedback_count > 0 else 0.0
            
            # Update cluster
            conn.execute("""
                UPDATE clusters SET
                    feedback_count = ?,
                    source_distribution = ?,
                    segment_distribution = ?,
                    first_observed_at = ?,
                    last_observed_at = ?,
                    related_product_areas = ?,
                    cluster_confidence = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE cluster_id = ?
            """, (
                feedback_count,
                json.dumps(source_dist) if source_dist else None,
                json.dumps(segment_dist) if segment_dist else None,
                first_obs.isoformat() if first_obs else None,
                last_obs.isoformat() if last_obs else None,
                json.dumps(list(product_areas)) if product_areas else None,
                cluster_confidence,
                cluster_id,
            ))
            conn.commit()
        
        return self.get_cluster(cluster_id)
    
    def _row_to_cluster(self, row: sqlite3.Row) -> Cluster:
        return Cluster(
            cluster_id=row["cluster_id"],
            product_id=row["product_id"],
            problem_title=row["problem_title"],
            problem_description=row["problem_description"],
            feedback_count=row["feedback_count"],
            source_distribution=json.loads(row["source_distribution"]) if row["source_distribution"] else None,
            segment_distribution=json.loads(row["segment_distribution"]) if row["segment_distribution"] else None,
            first_observed_at=datetime.fromisoformat(row["first_observed_at"]) if row["first_observed_at"] else None,
            last_observed_at=datetime.fromisoformat(row["last_observed_at"]) if row["last_observed_at"] else None,
            related_product_areas=json.loads(row["related_product_areas"]) if row["related_product_areas"] else None,
            cluster_confidence=row["cluster_confidence"],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else datetime.now(),
            updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else datetime.now(),
        )
    
    def _row_to_cluster_feedback(self, row: sqlite3.Row) -> ClusterFeedback:
        return ClusterFeedback(
            cluster_id=row["cluster_id"],
            feedback_id=row["feedback_id"],
            similarity_score=row["similarity_score"],
            is_representative=bool(row["is_representative"]),
            assigned_at=datetime.fromisoformat(row["assigned_at"]) if row["assigned_at"] else datetime.now(),
        )
```

### Test Contract (Fake Repository)

**Location**: `tests/unit/test_repository.py`

```python
class FakeClusterRepository:
    """In-memory fake for unit tests."""
    
    def __init__(self):
        self._clusters: Dict[int, Cluster] = {}
        self._cluster_feedback: Dict[Tuple[int, int], ClusterFeedback] = {}
        self._next_id = 1
    
    def create_cluster(self, create, member_feedback_ids, similarity_scores, representative_ids):
        cluster = Cluster(
            cluster_id=self._next_id,
            product_id=create.product_id,
            problem_title=create.problem_title,
            problem_description=create.problem_description,
            feedback_count=len(member_feedback_ids),
            source_distribution=None,
            segment_distribution=None,
            first_observed_at=None,
            last_observed_at=None,
            related_product_areas=None,
            cluster_confidence=0.0,
            status="active",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        self._clusters[self._next_id] = cluster
        for fid in member_feedback_ids:
            self._cluster_feedback[(self._next_id, fid)] = ClusterFeedback(
                cluster_id=self._next_id,
                feedback_id=fid,
                similarity_score=similarity_scores.get(fid, 0.0),
                is_representative=fid in representative_ids,
                assigned_at=datetime.now(),
            )
        self._next_id += 1
        return cluster
    
    def get_cluster(self, cluster_id):
        return self._clusters.get(cluster_id)
    
    def get_clusters_by_product(self, product_id, status=None):
        clusters = [c for c in self._clusters.values() if c.product_id == product_id]
        if status:
            clusters = [c for c in clusters if c.status == status]
        return sorted(clusters, key=lambda c: -c.feedback_count)
    
    def get_active_clusters(self, product_id):
        return self.get_clusters_by_product(product_id, status="active")
    
    def update_cluster(self, cluster_id, update):
        cluster = self._clusters.get(cluster_id)
        if not cluster:
            return None
        # Create new with updates (dataclass is frozen)
        updates = {}
        if update.problem_title is not None:
            updates["problem_title"] = update.problem_title
        if update.problem_description is not None:
            updates["problem_description"] = update.problem_description
        if update.status is not None:
            updates["status"] = update.status
        # Use dataclass replace
        from dataclasses import replace
        updated = replace(cluster, **updates, updated_at=datetime.now())
        self._clusters[cluster_id] = updated
        return updated
    
    def delete_cluster(self, cluster_id):
        if cluster_id in self._clusters:
            del self._clusters[cluster_id]
            # Delete cluster_feedback
            keys_to_del = [k for k in self._cluster_feedback if k[0] == cluster_id]
            for k in keys_to_del:
                del self._cluster_feedback[k]
            return True
        return False
    
    def merge_clusters(self, source_id, target_id):
        if source_id == target_id:
            raise RepositoryError("Cannot merge cluster into itself")
        # Move feedback
        for (cid, fid), cf in list(self._cluster_feedback.items()):
            if cid == source_id:
                del self._cluster_feedback[(cid, fid)]
                self._cluster_feedback[(target_id, fid)] = cf
        # Update source status
        if source_id in self._clusters:
            from dataclasses import replace
            self._clusters[source_id] = replace(self._clusters[source_id], status="merged")
        return self.recompute_cluster_metadata(target_id)
    
    def split_cluster(self, cluster_id, feedback_ids_to_move, new_title, new_description):
        cluster = self._clusters.get(cluster_id)
        if not cluster:
            raise RepositoryError("Cluster not found")
        # Create new cluster
        new_cluster = Cluster(
            cluster_id=self._next_id,
            product_id=cluster.product_id,
            problem_title=new_title,
            problem_description=new_description,
            feedback_count=len(feedback_ids_to_move),
            source_distribution=None,
            segment_distribution=None,
            first_observed_at=None,
            last_observed_at=None,
            related_product_areas=None,
            cluster_confidence=0.0,
            status="active",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        self._clusters[self._next_id] = new_cluster
        # Move feedback
        for fid in feedback_ids_to_move:
            if (cluster_id, fid) in self._cluster_feedback:
                cf = self._cluster_feedback.pop((cluster_id, fid))
                self._cluster_feedback[(self._next_id, fid)] = cf
        # Update original status
        from dataclasses import replace
        self._clusters[cluster_id] = replace(cluster, status="split")
        self._next_id += 1
        return new_cluster
    
    def move_feedback(self, feedback_id, from_cluster_id, to_cluster_id, similarity_score, is_representative):
        if (from_cluster_id, feedback_id) not in self._cluster_feedback:
            raise RepositoryError("Feedback not in source cluster")
        cf = self._cluster_feedback.pop((from_cluster_id, feedback_id))
        self._cluster_feedback[(to_cluster_id, feedback_id)] = ClusterFeedback(
            cluster_id=to_cluster_id,
            feedback_id=feedback_id,
            similarity_score=similarity_score,
            is_representative=is_representative,
            assigned_at=datetime.now(),
        )
        self.recompute_cluster_metadata(from_cluster_id)
        self.recompute_cluster_metadata(to_cluster_id)
    
    def get_cluster_members(self, cluster_id):
        return [cf for (cid, fid), cf in self._cluster_feedback.items() if cid == cluster_id]
    
    def get_representative_feedback(self, cluster_id):
        return [fid for (cid, fid), cf in self._cluster_feedback.items() 
                if cid == cluster_id and cf.is_representative]
    
    def archive_active_clusters(self, product_id):
        count = 0
        for cluster in self._clusters.values():
            if cluster.product_id == product_id and cluster.status == "active":
                from dataclasses import replace
                self._clusters[cluster.cluster_id] = replace(cluster, status="archived")
                count += 1
        return count
    
    def recompute_cluster_metadata(self, cluster_id):
        # Simplified for fake
        return self.get_cluster(cluster_id)
```