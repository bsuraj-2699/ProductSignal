"""
Database Repository for Experiment Hypothesis Generation.

Handles CRUD operations for experiments and evidence linking.
"""

import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from productsignal.db.connection import get_connection
from .models import (
    Experiment,
    EvidenceReference,
    VersionSnapshot,
    ExperimentGenerationRequest,
    ExperimentComponent,
    EvidenceReference as EvidenceReferenceModel,
    ValidationResult,
)
from .models import (
    ExperimentError,
    DatabaseError,
)


class ExperimentRepository:
    """Repository for experiment database operations."""
    
    def __init__(self, db_path: Optional[str] = None):
        """Initialize repository."""
        self._db_path = db_path
    
    def _get_connection(self):
        """Get database connection."""
        from productsignal.db.connection import get_connection
        return get_connection()
    
    def create(self, experiment: 'Experiment') -> int:
        """
        Create a new experiment record.
        
        Args:
            experiment: Experiment to create
            
        Returns:
            Created experiment_id
            
        Raises:
            DatabaseError: If creation fails
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.execute("""
                    INSERT INTO experiments (
                        opportunity_id, opportunity_brief_id, product_id,
                        status, problem_statement, hypothesis_statement,
                        target_segment, primary_metric, secondary_metrics,
                        test_approach, guardrails, evidence_references,
                        version_history, generated_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    1,  # opportunity_id - will be set by service
                    1,  # opportunity_brief_id
                    1,  # product_id
                    "draft",  # status
                    "",  # problem_statement
                    "",  # hypothesis_statement
                    "",  # target_segment
                    "",  # primary_metric
                    json.dumps([]),  # secondary_metrics
                    "",  # test_approach
                    "",  # guardrails
                    json.dumps([]),  # evidence_references
                    json.dumps([]),  # version_history
                    datetime.utcnow().isoformat(),
                    datetime.utcnow().isoformat(),
                ))
                conn.commit()
                return cursor.lastrowid
        except sqlite3.Error as e:
            raise DatabaseError(f"Failed to create experiment: {e}") from e
    
    def get(self, experiment_id: int) -> Optional[Dict]:
        """Get experiment by ID with full content."""
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT * FROM experiments WHERE experiment_id = ?
            """, (experiment_id,)).fetchone()
            
            if row:
                return dict(row)
            return None
    
    def get_by_opportunity(self, opportunity_id: int) -> List[Dict]:
        """Get all experiments for an opportunity."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM experiments WHERE opportunity_id = ?
            """, (opportunity_id,)).fetchall()
            return [dict(row) for row in rows]
    
    def get_by_brief(self, opportunity_brief_id: int) -> List[Dict]:
        """Get all experiments for an opportunity brief."""
        with self._get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM experiments WHERE opportunity_brief_id = ?
            """, (opportunity_brief_id,)).fetchall()
            return [dict(row) for row in rows]
    
    def update(self, experiment_id: int, **kwargs) -> bool:
        """
        Update experiment fields.
        
        Args:
            experiment_id: Experiment ID
            **kwargs: Fields to update
            
        Returns:
            True if updated, False if not found
        """
        if not kwargs:
            return False
            
        # Build dynamic update query
        fields = []
        values = []
        for key, value in kwargs.items():
            if key in ['status', 'problem_statement', 'hypothesis_statement', 
                       'target_segment', 'primary_metric', 'test_approach', 
                       'guardrails', 'evidence_references', 'version_history',
                       'updated_at']:
                fields.append(f"{key} = ?")
                if isinstance(value, (list, dict)):
                    values.append(json.dumps(value))
                else:
                    values.append(value)
        
        if not fields:
            return False
            
        values.append(datetime.utcnow().isoformat())  # updated_at
        fields.append("updated_at = ?")
        
        values.append(experiment_id)
        
        try:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    f"UPDATE experiments SET {', '.join(fields)} WHERE experiment_id = ?",
                    values
                )
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.Error as e:
            raise DatabaseError(f"Failed to update experiment: {e}") from e
    
    def update_status(self, experiment_id: int, status: str, rationale: Optional[str] = None) -> bool:
        """
        Update experiment status with version history.
        
        Args:
            experiment_id: Experiment ID
            status: New status
            rationale: Optional rationale for status change
            
        Returns:
            True if updated, False if not found
        """
        valid_statuses = {'draft', 'reviewed', 'approved', 'archived'}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")
        
        # Get current experiment for version history
        experiment = self.get(experiment_id)
        if not experiment:
            return False
        
        # Create version snapshot
        snapshot = {
            "timestamp": datetime.utcnow().isoformat(),
            "user": "product_manager",  # Would come from auth in real implementation
            "changes": {"status": {"old": experiment.get('status'), "new": status}},
            "status_snapshot": status,
        }
        
        if rationale:
            snapshot["changes"]["rationale"] = rationale
        
        # Update status and append to version history
        version_history = experiment.get('version_history', [])
        if isinstance(version_history, str):
            version_history = json.loads(version_history)
        version_history.append(snapshot)
        
        return self.update(
            experiment_id,
            status=status,
            version_history=version_history,
            updated_at=datetime.utcnow().isoformat()
        )
    
    def append_version(self, experiment_id: int, snapshot: Dict) -> bool:
        """
        Append version snapshot to experiment's version history.
        
        Args:
            experiment_id: Experiment ID
            snapshot: Version snapshot dict
            
        Returns:
            True if appended, False if not found
        """
        experiment = self.get(experiment_id)
        if not experiment:
            return False
        
        version_history = experiment.get('version_history', [])
        if isinstance(version_history, str):
            version_history = json.loads(version_history)
        version_history.append(snapshot)
        
        return self.update(
            experiment_id,
            version_history=version_history,
            updated_at=datetime.utcnow().isoformat()
        )
    
    def list_by_product(self, product_id: int, status: Optional[str] = None) -> List[Dict]:
        """List experiments for a product, optionally filtered by status."""
        with self._get_connection() as conn:
            if status:
                rows = conn.execute("""
                    SELECT * FROM experiments WHERE product_id = ? AND status = ?
                """, (product_id, status)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM experiments WHERE product_id = ?
                """, (product_id,)).fetchall()
            return [dict(row) for row in rows]
    
    def get_evidence_for_experiment(self, experiment_id: int) -> List[Dict]:
        """
        Get evidence references with feedback details for an experiment.
        
        Args:
            experiment_id: Experiment ID
            
        Returns:
            List of evidence references with feedback details
        """
        experiment = self.get(experiment_id)
        if not experiment:
            return []
        
        evidence_refs = experiment.get('evidence_references', [])
        if isinstance(evidence_refs, str):
            evidence_refs = json.loads(evidence_refs)
        
        if not evidence_refs:
            return []
        
        # Get feedback IDs
        feedback_ids = [ref.get('feedback_id') for ref in evidence_refs if ref.get('feedback_id')]
        if not feedback_ids:
            return []
        
        # Get feedback details
        placeholders = ','.join('?' * len(feedback_ids))
        with self._get_connection() as conn:
            rows = conn.execute(f"""
                SELECT feedback_id, feedback_text, source, created_at, customer_segment, product_area
                FROM feedback WHERE feedback_id IN ({placeholders})
            """, feedback_ids).fetchall()
            
            feedback_map = {row['feedback_id']: dict(row) for row in rows}
            
            # Enrich evidence references with feedback details
            enriched = []
            for ref in evidence_refs:
                feedback_id = ref.get('feedback_id')
                if feedback_id in feedback_map:
                    fb = feedback_map[feedback_id]
                    enriched.append({
                        **ref,
                        'feedback_text': fb['feedback_text'],
                        'source': fb['source'],
                        'created_at': fb['created_at'],
                        'customer_segment': fb['customer_segment'],
                        'product_area': fb['product_area'],
                    })
                else:
                    enriched.append(ref)
            
            return enriched
    
    def get_feedback_by_id(self, feedback_id: int) -> Optional[Dict]:
        """Get full feedback record by ID."""
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT * FROM feedback WHERE feedback_id = ?
            """, (feedback_id,)).fetchone()
            return dict(row) if row else None
    
    def get_opportunity_brief(self, brief_id: int) -> Optional[Dict]:
        """Get opportunity brief by ID."""
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT * FROM opportunity_briefs WHERE brief_id = ?
            """, (brief_id,)).fetchone()
            if row:
                brief = dict(row)
                # Parse JSON fields
                for field in ['evidence_quotes', 'affected_segments', 'evidence_summary']:
                    if brief.get(field) and isinstance(brief[field], str):
                        try:
                            brief[field] = json.loads(brief[field])
                        except json.JSONDecodeError:
                            pass
                return brief
            return None
    
    def get_cluster_for_opportunity(self, opportunity_id: int) -> Optional[int]:
        """Get cluster ID for an opportunity."""
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT cluster_id FROM opportunities WHERE opportunity_id = ?
            """, (opportunity_id,)).fetchone()
            return row[0] if row else None
    
    def get_cluster_feedback_summary(self, cluster_id: int) -> Optional[Dict]:
        """Get aggregated feedback summary for a cluster."""
        with self._get_connection() as conn:
            # Get cluster info
            cluster_row = conn.execute("""
                SELECT * FROM clusters WHERE cluster_id = ?
            """, (cluster_id,)).fetchone()
            
            if not cluster_row:
                return None
            
            cluster = dict(cluster_row)
            
            # Get feedback details
            feedback_rows = conn.execute("""
                SELECT f.*, c.category, c.severity, c.sentiment, c.confidence
                FROM feedback f
                JOIN classifications c ON f.feedback_id = c.feedback_id
                JOIN cluster_feedback cf ON f.feedback_id = cf.feedback_id
                WHERE cf.cluster_id = ? AND c.classification_status = 'active'
            """, (cluster_id,)).fetchall()
            
            feedback_list = [dict(row) for row in feedback_rows]
            
            # Calculate distributions
            category_dist = {}
            severity_dist = {}
            sentiment_dist = {}
            segment_dist = {}
            source_dist = {}
            confidences = []
            
            for fb in feedback_list:
                cat = fb.get('category', 'unknown')
                sev = fb.get('severity', 'unknown')
                sent = fb.get('sentiment', 'unknown')
                seg = fb.get('customer_segment', 'unknown')
                src = fb.get('source', 'unknown')
                conf = fb.get('confidence')
                
                category_dist[cat] = category_dist.get(cat, 0) + 1
                severity_dist[sev] = severity_dist.get(sev, 0) + 1
                sentiment_dist[sent] = sentiment_dist.get(sent, 0) + 1
                segment_dist[seg] = segment_dist.get(seg, 0) + 1
                source_dist[src] = source_dist.get(src, 0) + 1
                if conf is not None:
                    confidences.append(conf)
            
            # Date range
            dates = [fb.get('created_at') for fb in feedback_list if fb.get('created_at')]
            min_date = min(dates) if dates else None
            max_date = max(dates) if dates else None
            
            return {
                'cluster_id': cluster_id,
                'product_id': cluster['product_id'],
                'feedback_count': len(feedback_list),
                'category_distribution': category_dist,
                'severity_distribution': severity_dist,
                'sentiment_distribution': sentiment_dist,
                'segment_distribution': segment_dist,
                'source_distribution': source_dist,
                'date_range': {
                    'min_date': min_date,
                    'max_date': max_date,
                },
                'avg_confidence': sum(confidences) / len(confidences) if confidences else 0.0,
                'evidence_quotes': [fb.get('feedback_text', '')[:500] for fb in feedback_list[:10]],
            }


class FakeExperimentRepository:
    """In-memory fake repository for testing."""
    
    def __init__(self):
        self._experiments = {}
        self._next_id = 1
    
    def create(self, experiment) -> int:
        experiment_id = self._next_id
        self._next_id += 1
        experiment.experiment_id = experiment_id
        self._experiments[experiment_id] = experiment
        return experiment_id
    
    def get(self, experiment_id: int):
        return self._experiments.get(experiment_id)
    
    def get_by_opportunity(self, opportunity_id: int):
        return [e for e in self._experiments.values() if e.opportunity_id == opportunity_id]
    
    def get_by_brief(self, brief_id: int):
        return [e for e in self._experiments.values() if e.opportunity_brief_id == brief_id]
    
    def update(self, experiment_id: int, **kwargs) -> bool:
        if experiment_id not in self._experiments:
            return False
        exp = self._experiments[experiment_id]
        for key, value in kwargs.items():
            setattr(exp, key, value)
        return True
    
    def update_status(self, experiment_id: int, status: str, rationale: Optional[str] = None) -> bool:
        if experiment_id not in self._experiments:
            return False
        exp = self._experiments[experiment_id]
        old_status = exp.status
        exp.status = status
        # Add version history
        if not hasattr(exp, 'version_history') or exp.version_history is None:
            exp.version_history = []
        exp.version_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "user": "test_user",
            "changes": {"status": {"old": old_status, "new": status}},
            "status_snapshot": status,
        })
        return True
    
    def append_version(self, experiment_id: int, snapshot: dict) -> bool:
        if experiment_id not in self._experiments:
            return False
        exp = self._experiments[experiment_id]
        if not hasattr(exp, 'version_history') or exp.version_history is None:
            exp.version_history = []
        exp.version_history.append(snapshot)
        return True
    
    def list_by_product(self, product_id: int, status: Optional[str] = None):
        results = [e for e in self._experiments.values() if e.product_id == product_id]
        if status:
            results = [e for e in results if e.status == status]
        return results
    
    def get_evidence_for_experiment(self, experiment_id: int):
        exp = self._experiments.get(experiment_id)
        if not exp:
            return []
        return getattr(exp, 'evidence_references', [])
    
    def get_feedback_by_id(self, feedback_id: int):
        return None  # Mock
    
    def get_opportunity_brief(self, brief_id: int):
        return None  # Mock
    
    def get_cluster_for_opportunity(self, opportunity_id: int):
        return None  # Mock
    
    def get_cluster_feedback_summary(self, cluster_id: int):
        return None  # Mock