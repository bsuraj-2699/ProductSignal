"""
Database repository for Opportunity Scoring.

Handles CRUD operations for opportunities and opportunity evidence.
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..db.connection import get_connection
from .models import (
    OpportunityScoringResult,
    DimensionScores,
    ScoringRationale,
    ScoringWeights,
    MissingInformation,
    ClusterFeedbackSummary,
    ScoringContext,
)
from ..clustering.repository import SqliteClusterRepository


class OpportunityRepository:
    """Repository for opportunity scoring database operations."""
    
    def __init__(self, db_path: Optional[str] = None):
        """Initialize repository."""
        self._db_path = db_path
    
    def create_opportunity(
        self,
        product_id: int,
        cluster_id: int,
        result: OpportunityScoringResult,
    ) -> int:
        """
        Create a new opportunity from scoring result.
        
        Args:
            product_id: Product ID
            cluster_id: Cluster ID
            result: OpportunityScoringResult from ScoringEngine
            
        Returns:
            Created opportunity_id
        """
        with get_connection(self._db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO opportunities (
                    product_id,
                    cluster_id,
                    opportunity_score,
                    frequency_score,
                    severity_score,
                    segment_impact_score,
                    recency_score,
                    business_relevance_score,
                    scoring_weights,
                    scoring_rationale,
                    missing_information,
                    status,
                    created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'identified', ?, ?)
            """, (
                product_id,
                cluster_id,
                result.opportunity_score,
                result.dimension_scores.frequency,
                result.dimension_scores.severity,
                result.dimension_scores.segment_impact,
                result.dimension_scores.recency,
                result.dimension_scores.business_relevance,
                json.dumps(result.scoring_weights.model_dump()),
                json.dumps(result.rationale.model_dump()),
                json.dumps([m.model_dump() for m in result.missing_information]),
                datetime.utcnow().isoformat(),
                datetime.utcnow().isoformat(),
            ))
            conn.commit()
            return cursor.lastrowid
    
    def get_opportunity(self, opportunity_id: int) -> Optional[Dict[str, Any]]:
        """Get opportunity by ID."""
        with get_connection(self._db_path) as conn:
            row = conn.execute("""
                SELECT * FROM opportunities WHERE opportunity_id = ?
            """, (opportunity_id,)).fetchone()
            
            if row:
                return dict(row)
            return None
    
    def get_opportunities_for_product(
        self,
        product_id: int,
        status: Optional[str] = None,
        min_score: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Get opportunities for a product with optional filters.
        
        Args:
            product_id: Product ID
            status: Filter by status (identified, reviewed, approved, rejected, archived)
            min_score: Minimum opportunity score
            limit: Maximum results
            offset: Pagination offset
            
        Returns:
            List of opportunity records
        """
        query = "SELECT * FROM opportunities WHERE product_id = ?"
        params = [product_id]
        
        if status:
            query += " AND status = ?"
            params.append(status)
        
        if min_score is not None:
            query += " AND opportunity_score >= ?"
            params.append(min_score)
        
        query += " ORDER BY opportunity_score DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        with get_connection(self._db_path) as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]
    
    def get_opportunities_for_cluster(self, cluster_id: int) -> List[Dict[str, Any]]:
        """Get all opportunities linked to a cluster."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute("""
                SELECT * FROM opportunities WHERE cluster_id = ?
            """, (cluster_id,)).fetchall()
            return [dict(row) for row in rows]
    
    def update_opportunity_status(
        self,
        opportunity_id: int,
        status: str,
        rationale: Optional[str] = None,
    ) -> bool:
        """
        Update opportunity status.
        
        Args:
            opportunity_id: Opportunity ID
            status: New status (identified, reviewed, approved, rejected, archived)
            rationale: Optional rationale for status change
            
        Returns:
            True if updated, False if not found
        """
        valid_statuses = {'identified', 'reviewed', 'approved', 'rejected', 'archived'}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")
        
        with get_connection(self._db_path) as conn:
            if rationale:
                cursor = conn.execute("""
                    UPDATE opportunities 
                    SET status = ?, scoring_rationale = ?, updated_at = ?
                    WHERE opportunity_id = ?
                """, (status, rationale, datetime.utcnow().isoformat(), opportunity_id))
            else:
                cursor = conn.execute("""
                    UPDATE opportunities 
                    SET status = ?, updated_at = ?
                    WHERE opportunity_id = ?
                """, (status, datetime.utcnow().isoformat(), opportunity_id))
            conn.commit()
            return cursor.rowcount > 0
    
    def update_opportunity_score(
        self,
        opportunity_id: int,
        result: OpportunityScoringResult,
    ) -> bool:
        """Update opportunity scores (re-scoring)."""
        with get_connection(self._db_path) as conn:
            cursor = conn.execute("""
                UPDATE opportunities 
                SET opportunity_score = ?,
                    frequency_score = ?,
                    severity_score = ?,
                    segment_impact_score = ?,
                    recency_score = ?,
                    business_relevance_score = ?,
                    scoring_weights = ?,
                    scoring_rationale = ?,
                    missing_information = ?,
                    updated_at = ?
                WHERE opportunity_id = ?
            """, (
                result.opportunity_score,
                result.dimension_scores.frequency,
                result.dimension_scores.severity,
                result.dimension_scores.segment_impact,
                result.dimension_scores.recency,
                result.dimension_scores.business_relevance,
                json.dumps(result.scoring_weights.model_dump()),
                json.dumps(result.rationale.model_dump()),
                json.dumps([m.model_dump() for m in result.missing_information]),
                datetime.utcnow().isoformat(),
                opportunity_id,
            ))
            conn.commit()
            return cursor.rowcount > 0
    
    def add_evidence(
        self,
        opportunity_id: int,
        feedback_id: int,
        evidence_type: str,
        relevance_score: float,
        note: Optional[str] = None,
    ) -> int:
        """
        Add evidence link to opportunity.
        
        Args:
            opportunity_id: Opportunity ID
            feedback_id: Feedback ID
            evidence_type: Type of evidence (direct_quote, aggregated_statistic, pattern_observation)
            relevance_score: Relevance 0.0-1.0
            note: Optional note
            
        Returns:
            Created evidence_id
        """
        valid_types = {'direct_quote', 'aggregated_statistic', 'pattern_observation'}
        if evidence_type not in valid_types:
            raise ValueError(f"Invalid evidence_type: {evidence_type}. Must be one of {valid_types}")
        
        if not 0.0 <= relevance_score <= 1.0:
            raise ValueError("relevance_score must be between 0.0 and 1.0")
        
        with get_connection(self._db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO opportunity_evidence (
                    opportunity_id,
                    feedback_id,
                    evidence_type,
                    relevance_score,
                    note,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                opportunity_id,
                feedback_id,
                evidence_type,
                relevance_score,
                note,
                datetime.utcnow().isoformat(),
            ))
            conn.commit()
            return cursor.lastrowid
    
    def get_evidence_for_opportunity(self, opportunity_id: int) -> List[Dict[str, Any]]:
        """Get all evidence for an opportunity."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute("""
                SELECT oe.*, f.feedback_text, f.source, f.created_at as feedback_created
                FROM opportunity_evidence oe
                JOIN feedback f ON oe.feedback_id = f.feedback_id
                WHERE oe.opportunity_id = ?
                ORDER BY oe.relevance_score DESC
            """, (opportunity_id,)).fetchall()
            return [dict(row) for row in rows]


class ClusterScoringRepository:
    """Repository for fetching cluster feedback data needed for scoring."""
    
    def __init__(self, db_path: Optional[str] = None):
        self._db_path = db_path
        self._cluster_repo = SqliteClusterRepository(db_path)
    
    def get_cluster_feedback_summary(self, cluster_id: int) -> Optional[ClusterFeedbackSummary]:
        """
        Get aggregated feedback summary for a cluster.
        
        Joins cluster_feedback with feedback and classifications to get
        all statistics needed for scoring.
        """
        with get_connection(self._db_path) as conn:
            # Get cluster info
            cluster_row = conn.execute("""
                SELECT cluster_id, product_id FROM clusters WHERE cluster_id = ?
            """, (cluster_id,)).fetchone()
            
            if not cluster_row:
                return None
            
            product_id = cluster_row["product_id"]
            
            # Get feedback IDs in cluster
            feedback_rows = conn.execute("""
                SELECT cf.feedback_id, cf.similarity_score, cf.is_representative
                FROM cluster_feedback cf
                WHERE cf.cluster_id = ?
            """, (cluster_id,)).fetchall()
            
            if not feedback_rows:
                return ClusterFeedbackSummary(
                    cluster_id=cluster_id,
                    product_id=product_id,
                    feedback_count=0,
                    category_distribution={},
                    severity_distribution={},
                    sentiment_distribution={},
                    segment_distribution={},
                    date_range={},
                    avg_confidence=0.0,
                    source_distribution={},
                )
            
            feedback_ids = [row["feedback_id"] for row in feedback_rows]
            placeholders = ",".join("?" * len(feedback_ids))
            
            # Get feedback details
            feedback_data = conn.execute(f"""
                SELECT f.feedback_id, f.feedback_text, f.source, f.created_at,
                       f.customer_segment, f.product_area,
                       c.primary_category, c.severity, c.sentiment,
                       c.confidence, c.evidence_quotes
                FROM feedback f
                LEFT JOIN classifications c ON f.feedback_id = c.feedback_id 
                    AND c.classification_status = 'active' AND c.product_id = ?
                WHERE f.feedback_id IN ({placeholders})
            """, [product_id] + feedback_ids).fetchall()
            
            # Aggregate statistics
            category_dist = {}
            severity_dist = {}
            sentiment_dist = {}
            segment_dist = {}
            source_dist = {}
            confidences = []
            dates = []
            evidence_quotes = []
            
            for row in feedback_data:
                # Category distribution
                if row["primary_category"]:
                    cat = row["primary_category"]
                    category_dist[cat] = category_dist.get(cat, 0) + 1
                
                # Severity distribution
                if row["severity"]:
                    sev = row["severity"]
                    severity_dist[sev] = severity_dist.get(sev, 0) + 1
                
                # Sentiment distribution
                if row["sentiment"]:
                    sent = row["sentiment"]
                    sentiment_dist[sent] = sentiment_dist.get(sent, 0) + 1
                
                # Segment distribution
                if row["customer_segment"]:
                    seg = row["customer_segment"]
                    segment_dist[seg] = segment_dist.get(seg, 0) + 1
                
                # Source distribution
                if row["source"]:
                    src = row["source"]
                    source_dist[src] = source_dist.get(src, 0) + 1
                
                # Confidence
                if row["confidence"] is not None:
                    confidences.append(row["confidence"])
                
                # Dates
                if row["created_at"]:
                    try:
                        dates.append(datetime.fromisoformat(row["created_at"].replace('Z', '+00:00')))
                    except ValueError:
                        pass
                
                # Evidence quotes
                if row["evidence_quotes"]:
                    try:
                        quotes = json.loads(row["evidence_quotes"])
                        if isinstance(quotes, list):
                            for q in quotes:
                                if isinstance(q, dict) and "quote" in q:
                                    evidence_quotes.append(q["quote"])
                                elif isinstance(q, str):
                                    evidence_quotes.append(q)
                    except (json.JSONDecodeError, TypeError):
                        pass
            
            date_range = {}
            if dates:
                date_range["min_date"] = min(dates)
                date_range["max_date"] = max(dates)
            
            return ClusterFeedbackSummary(
                cluster_id=cluster_id,
                product_id=product_id,
                feedback_count=len(feedback_data),
                category_distribution=category_dist,
                severity_distribution=severity_dist,
                sentiment_distribution=sentiment_dist,
                segment_distribution=segment_dist,
                date_range=date_range,
                avg_confidence=sum(confidences) / len(confidences) if confidences else 0.0,
                source_distribution=source_dist,
                evidence_quotes=evidence_quotes[:20],  # Limit stored quotes
            )
    
    def get_all_clusters_for_scoring(self, product_id: int) -> List[int]:
        """Get all active cluster IDs for a product."""
        with get_connection(self._db_path) as conn:
            rows = conn.execute("""
                SELECT cluster_id FROM clusters 
                WHERE product_id = ? AND status = 'active'
                ORDER BY feedback_count DESC
            """, (product_id,)).fetchall()
            return [row["cluster_id"] for row in rows]


class FakeOpportunityRepository:
    """In-memory fake repository for testing."""
    
    def __init__(self):
        self._opportunities: Dict[int, Dict[str, Any]] = {}
        self._evidence: Dict[int, List[Dict[str, Any]]] = {}
        self._next_id = 1
    
    def create_opportunity(
        self,
        product_id: int,
        cluster_id: int,
        result: OpportunityScoringResult,
    ) -> int:
        opp_id = self._next_id
        self._next_id += 1
        
        self._opportunities[opp_id] = {
            "opportunity_id": opp_id,
            "product_id": product_id,
            "cluster_id": cluster_id,
            "opportunity_score": result.opportunity_score,
            "frequency_score": result.dimension_scores.frequency,
            "severity_score": result.dimension_scores.severity,
            "segment_impact_score": result.dimension_scores.segment_impact,
            "recency_score": result.dimension_scores.recency,
            "business_relevance_score": result.dimension_scores.business_relevance,
            "scoring_weights": result.scoring_weights.model_dump(),
            "scoring_rationale": result.rationale.model_dump(),
            "missing_information": [m.model_dump() for m in result.missing_information],
            "status": "identified",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }
        self._evidence[opp_id] = []
        return opp_id
    
    def get_opportunity(self, opportunity_id: int) -> Optional[Dict[str, Any]]:
        return self._opportunities.get(opportunity_id)
    
    def get_opportunities_for_product(
        self,
        product_id: int,
        status: Optional[str] = None,
        min_score: Optional[float] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        opps = [
            o for o in self._opportunities.values()
            if o["product_id"] == product_id
        ]
        
        if status:
            opps = [o for o in opps if o["status"] == status]
        if min_score is not None:
            opps = [o for o in opps if o["opportunity_score"] >= min_score]
        
        opps.sort(key=lambda x: x["opportunity_score"], reverse=True)
        return opps[offset:offset + limit]
    
    def get_opportunities_for_cluster(self, cluster_id: int) -> List[Dict[str, Any]]:
        return [
            o for o in self._opportunities.values()
            if o["cluster_id"] == cluster_id
        ]
    
    def update_opportunity_status(
        self,
        opportunity_id: int,
        status: str,
        rationale: Optional[str] = None,
    ) -> bool:
        if opportunity_id not in self._opportunities:
            return False
        
        valid_statuses = {'identified', 'reviewed', 'approved', 'rejected', 'archived'}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}")
        
        self._opportunities[opportunity_id]["status"] = status
        self._opportunities[opportunity_id]["updated_at"] = datetime.utcnow().isoformat()
        if rationale:
            self._opportunities[opportunity_id]["scoring_rationale"] = rationale
        return True
    
    def update_opportunity_score(
        self,
        opportunity_id: int,
        result: OpportunityScoringResult,
    ) -> bool:
        if opportunity_id not in self._opportunities:
            return False
        
        self._opportunities[opportunity_id].update({
            "opportunity_score": result.opportunity_score,
            "frequency_score": result.dimension_scores.frequency,
            "severity_score": result.dimension_scores.severity,
            "segment_impact_score": result.dimension_scores.segment_impact,
            "recency_score": result.dimension_scores.recency,
            "business_relevance_score": result.dimension_scores.business_relevance,
            "scoring_weights": result.scoring_weights.model_dump(),
            "scoring_rationale": result.rationale.model_dump(),
            "missing_information": [m.model_dump() for m in result.missing_information],
            "updated_at": datetime.utcnow().isoformat(),
        })
        return True
    
    def add_evidence(
        self,
        opportunity_id: int,
        feedback_id: int,
        evidence_type: str,
        relevance_score: float,
        note: Optional[str] = None,
    ) -> int:
        if opportunity_id not in self._opportunities:
            raise ValueError("Opportunity not found")
        
        evidence_id = len(self._evidence[opportunity_id]) + 1
        self._evidence[opportunity_id].append({
            "evidence_id": evidence_id,
            "opportunity_id": opportunity_id,
            "feedback_id": feedback_id,
            "evidence_type": evidence_type,
            "relevance_score": relevance_score,
            "note": note,
            "created_at": datetime.utcnow().isoformat(),
        })
        return evidence_id
    
    def get_evidence_for_opportunity(self, opportunity_id: int) -> List[Dict[str, Any]]:
        return self._evidence.get(opportunity_id, [])