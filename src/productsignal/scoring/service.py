"""
Opportunity Scoring Service.

Orchestrates the scoring engine and repository to create and manage
opportunities from classified feedback clusters.
"""

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ..config import ProductVibe, load_vibe_config
from ..product_context.repository import get_repository as get_product_repo
from .engine import ScoringEngine
from .models import (
    OpportunityScoringResult,
    ScoringWeights,
    ScoringContext,
    ClusterFeedbackSummary,
)
from .repository import (
    OpportunityRepository,
    ClusterScoringRepository,
    FakeOpportunityRepository,
)


@dataclass
class ScoringServiceResult:
    """Result of scoring operation."""
    opportunities_created: int
    opportunities_updated: int
    errors: List[str]
    opportunity_ids: List[int]


class ScoringService:
    """
    Service for creating and managing opportunity scores from clusters.
    
    Uses ScoringEngine for deterministic calculations and repositories
    for data access.
    """
    
    def __init__(
        self,
        opportunity_repo: Optional[OpportunityRepository] = None,
        cluster_repo: Optional[ClusterScoringRepository] = None,
        engine: Optional[ScoringEngine] = None,
    ):
        """
        Initialize scoring service.
        
        Args:
            opportunity_repo: Repository for opportunity CRUD (uses default if None)
            cluster_repo: Repository for cluster feedback data (uses default if None)
            engine: ScoringEngine instance (uses default if None)
        """
        self._opportunity_repo = opportunity_repo or OpportunityRepository()
        self._cluster_repo = cluster_repo or ClusterScoringRepository()
        self._engine = engine or ScoringEngine()
    
    def score_all_clusters(
        self,
        product_id: int,
        vibe: Optional[ProductVibe] = None,
        force_rescore: bool = False,
    ) -> ScoringServiceResult:
        """
        Score all active clusters for a product.
        
        Args:
            product_id: Product ID
            vibe: ProductVibe config (loads default if None)
            force_rescore: If True, re-score existing opportunities
            
        Returns:
            ScoringServiceResult with counts and any errors
        """
        if vibe is None:
            vibe = load_vibe_config("saas")
        
        # Use vibe weights if available
        if hasattr(vibe, 'scoring_weights') and vibe.scoring_weights:
            weights = ScoringWeights(
                frequency=vibe.scoring_weights.frequency,
                severity=vibe.scoring_weights.severity,
                segment_impact=vibe.scoring_weights.segment_impact,
                recency=vibe.scoring_weights.recency,
                business_relevance=vibe.scoring_weights.business_relevance,
            )
            engine = ScoringEngine(weights=weights)
        else:
            engine = self._engine
        
        # Get all active clusters for product
        cluster_ids = self._cluster_repo.get_all_clusters_for_scoring(product_id)
        
        created = 0
        updated = 0
        errors = []
        opportunity_ids = []
        
        for cluster_id in cluster_ids:
            try:
                opp_id = self._score_single_cluster(
                    cluster_id=cluster_id,
                    product_id=product_id,
                    engine=engine,
                    force_rescore=force_rescore,
                )
                if opp_id:
                    opportunity_ids.append(opp_id)
                    # Check if it was created or updated
                    existing = self._opportunity_repo.get_opportunities_for_cluster(cluster_id)
                    if len(existing) == 1 and existing[0]["opportunity_id"] == opp_id:
                        if force_rescore:
                            updated += 1
                        else:
                            created += 1
            except Exception as e:
                errors.append(f"Cluster {cluster_id}: {str(e)}")
        
        return ScoringServiceResult(
            opportunities_created=created,
            opportunities_updated=updated,
            errors=errors,
            opportunity_ids=opportunity_ids,
        )
    
    def _score_single_cluster(
        self,
        cluster_id: int,
        product_id: int,
        engine: ScoringEngine,
        force_rescore: bool = False,
    ) -> Optional[int]:
        """
        Score a single cluster and create/update opportunity.
        
        Args:
            cluster_id: Cluster ID
            product_id: Product ID
            engine: ScoringEngine instance
            force_rescore: If True, update existing opportunity
            
        Returns:
            Opportunity ID if successful, None if skipped
        """
        # Check if opportunity already exists
        existing_opps = self._opportunity_repo.get_opportunities_for_cluster(cluster_id)
        
        if existing_opps and not force_rescore:
            # Skip if already scored
            return existing_opps[0]["opportunity_id"]
        
        # Get cluster feedback summary
        cluster_summary = self._cluster_repo.get_cluster_feedback_summary(cluster_id)
        
        if not cluster_summary or cluster_summary.feedback_count == 0:
            return None
        
        # Build scoring context
        context = ScoringContext(cluster_summary=cluster_summary)
        
        # Calculate scores
        result = engine.calculate_all(context)
        
        if existing_opps:
            # Update existing
            opp_id = existing_opps[0]["opportunity_id"]
            self._opportunity_repo.update_opportunity_score(opp_id, result)
        else:
            # Create new
            opp_id = self._opportunity_repo.create_opportunity(
                product_id=product_id,
                cluster_id=cluster_id,
                result=result,
            )
            
            # Add evidence links
            self._add_evidence_links(opp_id, cluster_summary)
        
        return opp_id
    
    def _add_evidence_links(
        self,
        opportunity_id: int,
        cluster_summary: ClusterFeedbackSummary,
    ) -> None:
        """
        Add evidence links from feedback to opportunity.
        
        Links representative feedback and high-confidence items.
        """
        # In a real implementation, this would link specific feedback items
        # For now, we add a placeholder pattern observation
        pass
    
    def get_opportunity_details(self, opportunity_id: int) -> Optional[Dict[str, Any]]:
        """
        Get full opportunity details with evidence.
        
        Args:
            opportunity_id: Opportunity ID
            
        Returns:
            Full opportunity dict with evidence, or None if not found
        """
        opp = self._opportunity_repo.get_opportunity(opportunity_id)
        if not opp:
            return None
        
        evidence = self._opportunity_repo.get_evidence_for_opportunity(opportunity_id)
        opp["evidence"] = evidence
        
        # Parse JSON fields
        for field in ["scoring_weights", "scoring_rationale", "missing_information"]:
            if opp.get(field) and isinstance(opp[field], str):
                try:
                    opp[field] = json.loads(opp[field])
                except json.JSONDecodeError:
                    pass
        
        return opp
    
    def get_opportunity_rankings(
        self,
        product_id: int,
        status: Optional[str] = None,
        min_score: Optional[float] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get ranked opportunities for a product.
        
        Args:
            product_id: Product ID
            status: Filter by status
            min_score: Minimum opportunity score
            limit: Maximum results
            
        Returns:
            List of opportunities sorted by score descending
        """
        return self._opportunity_repo.get_opportunities_for_product(
            product_id=product_id,
            status=status,
            min_score=min_score,
            limit=limit,
        )
    
    def update_opportunity_status(
        self,
        opportunity_id: int,
        status: str,
        rationale: Optional[str] = None,
    ) -> bool:
        """Update opportunity status."""
        return self._opportunity_repo.update_opportunity_status(
            opportunity_id, status, rationale
        )


class FakeScoringService:
    """In-memory fake scoring service for testing."""
    
    def __init__(self):
        self._repo = FakeOpportunityRepository()
        self._engine = ScoringEngine()
    
    def score_all_clusters(
        self,
        product_id: int,
        vibe: Optional[ProductVibe] = None,
        force_rescore: bool = False,
    ) -> ScoringServiceResult:
        return ScoringServiceResult(
            opportunities_created=0,
            opportunities_updated=0,
            errors=[],
            opportunity_ids=[],
        )
    
    def get_opportunity_details(self, opportunity_id: int) -> Optional[Dict[str, Any]]:
        return self._repo.get_opportunity(opportunity_id)
    
    def get_opportunity_rankings(
        self,
        product_id: int,
        status: Optional[str] = None,
        min_score: Optional[float] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        return self._repo.get_opportunities_for_product(product_id, status, min_score, limit)
    
    def update_opportunity_status(
        self,
        opportunity_id: int,
        status: str,
        rationale: Optional[str] = None,
    ) -> bool:
        return self._repo.update_opportunity_status(opportunity_id, status, rationale)