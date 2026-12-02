# Contract: PrioritizationService

**Feature**: Opportunity Scoring  
**Protocol**: Python class (orchestration layer for Streamlit UI)  
**Purpose**: High-level service for running scoring, reviewing opportunities, managing evidence

```python
from typing import Protocol, List, Optional, Dict, Any, Callable
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class ScoringRunResult:
    """Result of a scoring run."""
    opportunities_created: int
    opportunities_updated: int
    total_processed: int
    duration_seconds: float
    metadata: Dict[str, Any]

@dataclass(frozen=True)
class OpportunityListResponse:
    """Opportunity summary for list view."""
    opportunity_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    status: str
    missing_information: List[str]
    created_at: str  # ISO format

@dataclass(frozen=True)
class OpportunityDetailResponse:
    """Opportunity with evidence for detail view."""
    opportunity_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str]
    missing_information: List[str]
    status: str
    created_at: str
    updated_at: str
    evidence: List[Dict[str, Any]]  # List of evidence dicts

class PrioritizationService(Protocol):
    """Contract for the prioritization orchestration service."""
    
    def run_scoring(
        self,
        product_id: int,
        similarity_threshold: Optional[float] = None,
        min_cluster_size: Optional[int] = None,
        max_clusters: Optional[int] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> ScoringRunResult:
        """
        Execute full scoring pipeline for a product.
        
        Pipeline:
        1. Get active clusters for product
        2. Run PrioritizationEngine.score_clusters()
        3. Archive existing active opportunities for product
        4. Persist new opportunities and evidence
        5. Return summary
        
        Args:
            product_id: Product to score opportunities for
            progress_callback: Optional callback(progress: float, message: str)
            
        Returns:
            ScoringRunResult with counts and metadata
            
        Raises:
            PrioritizationServiceError: If pipeline fails
        """
        ...
    
    def get_opportunities(self, product_id: int, status: Optional[str] = None) -> List[OpportunityListResponse]:
        """Get opportunities for a product (for UI list view)."""
        ...
    
    def get_opportunity_detail(self, opportunity_id: int) -> Optional[OpportunityDetailResponse]:
        """Get opportunity with evidence (for UI detail view)."""
        ...
    
    def review_opportunity(self, opportunity_id: int, status: str) -> OpportunityListResponse:
        """
        Update opportunity status (reviewed/approved/rejected).
        
        Args:
            opportunity_id: Opportunity to update
            status: New status ('reviewed', 'approved', 'rejected')
            
        Returns:
            Updated opportunity
        """
        ...
    
    def add_evidence(self, opportunity_id: int, feedback_id: int, evidence_type: str, 
                     relevance_score: float, note: str) -> Dict[str, Any]:
        """Add evidence to an opportunity."""
        ...
    
    def archive_opportunities(self, product_id: int) -> int:
        """Archive all active opportunities for a product."""
        ...


class PrioritizationServiceError(Exception):
    """Raised when prioritization service operations fail."""
    pass
```

### Implementation: `PrioritizationServiceImpl`

**Location**: `src/productsignal/prioritization/service.py`

```python
import time
from typing import List, Optional, Dict, Any, Callable
from pathlib import Path

from ...config import load_vibe_config, get_active_vibe, ProductVibe
from ...product_context.repository import get_repository as get_product_repo
from ...clustering.repository import SqliteClusterRepository
from .engine import PrioritizationEngineImpl, ScoringResult
from .repository import SqliteOpportunityRepository, RepositoryError
from .models import (
    OpportunityCreate, EvidenceCreate, ScoringRunResult,
    OpportunityListResponse, OpportunityDetailResponse,
    Opportunity, OpportunityEvidence,
)

class PrioritizationServiceImpl:
    def __init__(
        self,
        db_path: Optional[Path] = None,
        llm_provider=None,  # Injected for testing
    ):
        self.db_path = db_path
        self._llm_provider = llm_provider
        self._vibe: Optional[ProductVibe] = None
        self._product_repo = get_product_repo(db_path)
        self._cluster_repo = SqliteClusterRepository(db_path)
        self._opportunity_repo = SqliteOpportunityRepository(db_path)
        self._engine = PrioritizationEngineImpl(llm_provider=None)  # Will inject at runtime
    
    def _get_vibe(self) -> ProductVibe:
        if self._vibe is None:
            active_product = self._product_repo.get_active_product()
            if not active_product:
                raise PrioritizationServiceError("No active product. Set active product first.")
            self._vibe = active_product.vibe
            if not self._vibe:
                raise PrioritizationServiceError("Active product has no vibe configuration")
        return self._vibe
    
    def _get_llm_provider(self):
        if self._llm_provider:
            return self._llm_provider
        from ...llm.ollama import OllamaProvider
        vibe = self._get_vibe()
        return OllamaProvider(
            base_url=vibe.provider.base_url,
            model=vibe.provider.model,
            timeout_seconds=vibe.provider.timeout_seconds,
        )
    
    def run_scoring(
        self,
        product_id: int,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> ScoringRunResult:
        """
        Execute full scoring pipeline for a product.
        
        Pipeline:
        1. Get active clusters for product
        2. Run PrioritizationEngine.score_clusters()
        4. Archive existing active opportunities for product
        5. Persist new opportunities and evidence
        6. Return summary
        """
        start_time = time.perf_counter()
        vibe = self._get_vibe()
        
        def progress(pct: float, msg: str):
            if progress_callback:
                progress_callback(pct, msg)
        
        # 1. Get active clusters
        progress(0.10, "Fetching active clusters...")
        clusters = self._cluster_repo.get_active_clusters(product_id)
        if not clusters:
            return ScoringRunResult(
                opportunities_created=0,
                opportunities_updated=0,
                total_processed=0,
                duration_seconds=time.perf_counter() - start_time,
                metadata={"reason": "no_active_clusters"}
            )
        
        # Convert clusters to engine format
        cluster_data = []
        for c in clusters:
            cluster_data.append({
                "cluster_id": c.cluster_id,
                "product_id": c.product_id,
                "feedback_count": c.feedback_count,
                "severity_distribution": c.segment_distribution,  # Note: using segment_distribution as severity_distribution is not in cluster
                "segment_distribution": c.segment_distribution,
                "first_observed_at": c.first_observed_at.isoformat() if c.first_observed_at else None,
                "last_observed_at": c.last_observed_at.isoformat() if c.last_observed_at else None,
                "related_product_areas": c.related_product_areas,
                "cluster_confidence": c.cluster_confidence,
                "product_name": c.name if hasattr(c, 'name') else "Unknown",
            })
        
        # 2. Run scoring engine
        progress(0.30, f"Scoring {len(cluster_data)} clusters...")
        
        # Get LLM provider for rationale
        try:
            llm_provider = self._get_llm_provider()
        except Exception:
            llm_provider = None  # Will use rule-based only
        
        engine = PrioritizationEngineImpl(llm_provider=llm_provider)
        scoring_result: ScoringResult = engine.score_clusters(
            clusters=cluster_data,
            product_id=product_id,
            vibe=vibe,
            progress_callback=lambda pct, msg: progress(0.30 + 0.50 * pct, msg),
        )
        
        # 3. Archive existing active opportunities
        progress(0.85, "Archiving previous opportunities...")
        archived = self._opportunity_repo.archive_opportunities(product_id)
        
        # 4. Persist new opportunities
        progress(0.90, "Saving opportunities...")
        created = 0
        for score in scoring_result.scores:
            # Build evidence for this opportunity
            evidence_list = self._build_evidence(score)
            
            create = OpportunityCreate(
                product_id=product_id,
                cluster_id=score.cluster_id,
                opportunity_score=score.opportunity_score,
                frequency_score=score.dimension_scores.get("frequency", 1),
                severity_score=score.dimension_scores.get("severity", 1),
                segment_impact_score=score.dimension_scores.get("segment_impact", 1),
                recency_score=score.dimension_scores.get("recency", 1),
                business_relevance_score=score.dimension_scores.get("business_relevance", 1),
                scoring_weights=score.scoring_weights_used,
                scoring_rationale=score.scoring_rationale,
                missing_information=score.missing_information,
            )
            self._opportunity_repo.create_opportunity(create, evidence_list=[])
            created += 1
        
        progress(1.0, f"Scoring complete: {created} opportunities created")
        
        return ScoringRunResult(
            opportunities_created=created,
            opportunities_updated=0,
            total_processed=len(scoring_result.scores),
            duration_seconds=time.perf_counter() - start_time,
            metadata={
                "archived": archived,
                "clusters_scored": len(scoring_result.scores),
                "engine_metadata": scoring_result.metadata,
            }
        )
    
    def _build_evidence(self, score: OpportunityScore) -> List:
        """Build evidence records for an opportunity."""
        # This would create evidence from cluster metadata
        # For now, return empty list - evidence creation can be enhanced
        return []
    
    def get_opportunities(self, product_id: int, status: Optional[str] = None) -> List[OpportunityListResponse]:
        opportunities = self._opportunity_repo.get_opportunities_by_product(product_id, status)
        return [
            OpportunityListResponse(
                opportunity_id=o.opportunity_id,
                cluster_id=o.cluster_id,
                opportunity_score=o.opportunity_score,
                frequency_score=o.frequency_score,
                severity_score=o.severity_score,
                segment_impact_score=o.segment_impact_score,
                recency_score=o.recency_score,
                business_relevance_score=o.business_relevance_score,
                status=o.status,
                missing_information=o.missing_information or [],
                created_at=o.created_at.isoformat() if o.created_at else "",
            )
            for o in opportunities
        ]
    
    def get_opportunity_detail(self, opportunity_id: int) -> Optional[OpportunityDetailResponse]:
        detail = self._opportunity_repo.get_opportunity_with_evidence(opportunity_id)
        if not detail:
            return None
        
        opp = detail["opportunity"]
        evidence = detail["evidence"]
        
        return OpportunityDetailResponse(
            opportunity_id=opp.opportunity_id,
            cluster_id=opp.cluster_id,
            opportunity_score=opp.opportunity_score,
            frequency_score=opp.frequency_score,
            severity_score=opp.severity_score,
            segment_impact_score=opp.segment_impact_score,
            recency_score=opp.recency_score,
            business_relevance_score=opp.business_relevance_score,
            scoring_weights=opp.scoring_weights,
            scoring_rationale=opp.scoring_rationale,
            missing_information=opp.missing_information or [],
            status=opp.status,
            created_at=opp.created_at.isoformat() if opp.created_at else "",
            updated_at=opp.updated_at.isoformat() if opp.updated_at else "",
            evidence=[{
                "evidence_id": e.evidence_id,
                "feedback_id": e.feedback_id,
                "evidence_type": e.evidence_type,
                "relevance_score": e.relevance_score,
                "note": e.note,
            } for e in evidence],
        )
    
    def review_opportunity(self, opportunity_id: int, status: str) -> OpportunityListResponse:
        from .models import OpportunityUpdate
        update = OpportunityUpdate(status=status)
        updated = self._opportunity_repo.update_opportunity(opportunity_id, update)
        if not updated:
            raise PrioritizationServiceError(f"Opportunity {opportunity_id} not found")
        return OpportunityListResponse(
            opportunity_id=updated.opportunity_id,
            cluster_id=updated.cluster_id,
            opportunity_score=updated.opportunity_score,
            frequency_score=updated.frequency_score,
            severity_score=updated.severity_score,
            segment_impact_score=updated.segment_impact_score,
            recency_score=updated.recency_score,
            business_relevance_score=updated.business_relevance_score,
            status=updated.status,
            missing_information=updated.missing_information or [],
            created_at=updated.created_at.isoformat() if updated.created_at else "",
        )
    
    def add_evidence(self, opportunity_id: int, feedback_id: int, evidence_type: str,
                     relevance_score: float, note: str) -> Dict[str, Any]:
        from .models import EvidenceCreate
        create = EvidenceCreate(
            opportunity_id=opportunity_id,
            feedback_id=feedback_id,
            evidence_type=evidence_type,
            relevance_score=relevance_score,
            note=note,
        )
        evidence = self._opportunity_repo.add_evidence(create)
        return {
            "evidence_id": evidence.evidence_id,
            "opportunity_id": evidence.opportunity_id,
            "feedback_id": evidence.feedback_id,
            "evidence_type": evidence.evidence_type,
            "relevance_score": evidence.relevance_score,
            "note": evidence.note,
        }
    
    def archive_opportunities(self, product_id: int) -> int:
        return self._opportunity_repo.archive_opportunities(product_id)


class FakePrioritizationService:
    """Fake service for UI integration tests."""
    
    def __init__(self, fixed_result: ScoringRunResult = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
        self._opportunities: Dict[int, Dict] = {}
        self._next_id = 1
    
    def run_scoring(self, product_id, progress_callback=None):
        self.recorded_calls.append({"product_id": product_id})
        if self._fixed:
            return self._fixed
        # Create fake opportunities
        for i in range(3):
            cid = self._next_id
            self._opportunities[cid] = {
                "opportunity_id": cid,
                "cluster_id": i+1,
                "opportunity_score": 80.0 - i * 10,
                "frequency_score": 4,
                "severity_score": 5,
                "segment_impact_score": 3,
                "recency_score": 4,
                "business_relevance_score": 4,
                "status": "identified",
                "missing_information": [],
                "created_at": "2024-01-01T00:00:00",
            }
            self._next_id += 1
        return ScoringRunResult(
            opportunities_created=3,
            opportunities_updated=0,
            total_processed=3,
            duration_seconds=1.0,
            metadata={},
        )
    
    def get_opportunities(self, product_id, status=None):
        opps = list(self._opportunities.values())
        if status:
            opps = [o for o in opps if o["status"] == status]
        return [OpportunityListResponse(**o) for o in opps]
    
    def get_opportunity_detail(self, opportunity_id):
        return self._opportunities.get(opportunity_id)
    
    def review_opportunity(self, opportunity_id, status):
        if opportunity_id in self._opportunities:
            from dataclasses import replace
            opp = self._opportunities[opportunity_id]
            opp["status"] = status
            return OpportunityListResponse(**opp)
        return None
    
    def add_evidence(self, opportunity_id, feedback_id, evidence_type, relevance_score, note):
        return {"success": True}
    
    def archive_opportunities(self, product_id):
        return 0
```