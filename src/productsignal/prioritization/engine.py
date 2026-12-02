"""
Prioritization Engine for Opportunity Scoring.

Orchestrates the end-to-end scoring pipeline: dimension calc → LLM rationale → final score → persist.
"""

import time
from typing import Protocol, List, Optional, Dict, Any, Callable
from dataclasses import dataclass
from productsignal.config import ProductVibe
from productsignal.llm.base import LLMProvider

from .dimensions import (
    DimensionCalculator,
    FrequencyCalculator,
    SeverityCalculator,
    SegmentImpactCalculator,
    RecencyCalculator,
    BusinessRelevanceCalculator,
)
from .advisor import LLMScoreAdvisor, LLMScoreAdvisorImpl, ScoreAdvisorResult
from .models import (
    OpportunityScore,
    ScoringResult,
    ClusterAssignment,
    ClusterResult,
)


class PrioritizationEngine(Protocol):
    """Contract for the scoring orchestration engine."""
    
    def score_clusters(
        self,
        clusters: List[Dict[str, Any]],
        product_id: int,
        vibe: ProductVibe,
        llm_provider=None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> "ScoringResult":
        """
        Score all clusters for a product.
        
        Pipeline per cluster:
        1. Calculate 5 dimension scores using rule-based calculators
        2. Get LLM recommendations for each dimension (optional)
        3. Compute final score: weighted_sum × 20 (deterministic Python)
        4. Combine rule-based + LLM reasoning for transparency
        5. Return scored opportunities sorted by score descending
        
        Args:
            clusters: List of cluster metadata dicts
            product_id: Product being scored
            vibe: Active ProductVibe with weights and config
            llm_provider: Optional LLM for rationale
            progress_callback: Optional callback(progress: float, message: str)
            
        Returns:
            ScoringResult with scored opportunities sorted by score DESC
            
        Raises:
            ScoringError: If pipeline fails
        """
        ...


class ScoringError(Exception):
    """Raised when scoring pipeline fails."""
    pass


@dataclass(frozen=True)
class OpportunityScore:
    """Complete scoring result for one cluster."""
    cluster_id: int
    opportunity_score: float          # 20-100 (final)
    weighted_sum: float               # Σ(score × weight)
    dimension_scores: Dict[str, int]  # {dimension: 1-5}
    dimension_reasoning: Dict[str, str]  # {dimension: reasoning}
    dimension_weights: Dict[str, float]  # {dimension: weight}
    missing_information: List[str]    # Flags for missing data
    scoring_rationale: str            # LLM overall rationale
    llm_confidence: float             # LLM confidence in recommendations
    scoring_weights_used: Dict[str, float]  # Weights used for this scoring

@dataclass(frozen=True)
class ScoringResult:
    """Result of scoring all clusters for a product."""
    scores: List["OpportunityScore"]
    total_clusters: int
    duration_seconds: float
    metadata: Dict[str, Any]


class PrioritizationEngineImpl:
    def __init__(self, llm_provider=None):
        self._llm_provider = llm_provider
    
    def score_clusters(
        self,
        clusters: List[Dict[str, Any]],
        product_id: int,
        vibe: "ProductVibe",
        llm_provider=None,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> "ScoringResult":
        start_time = time.perf_counter()
        vibe = vibe
        
        # Initialize calculators
        freq_calc = FrequencyCalculator(vibe)
        sev_calc = SeverityCalculator(vibe)
        seg_calc = SegmentImpactCalculator(vibe)
        rec_calc = RecencyCalculator(vibe)
        biz_calc = BusinessRelevanceCalculator(vibe)
        
        calculators: Dict[str, Any] = {
            "frequency": freq_calc,
            "severity": sev_calc,
            "segment_impact": seg_calc,
            "recency": rec_calc,
            "business_relevance": biz_calc,
        }
        
        # Initialize LLM advisor if provider available
        advisor = None
        provider = llm_provider or self._llm_provider
        if provider:
            from .advisor import LLMScoreAdvisorImpl
            advisor = LLMScoreAdvisorImpl(provider, vibe)
        
        scored = []
        total = len(clusters)
        
        for i, cluster in enumerate(clusters):
            if progress_callback:
                progress_callback((i + 1) / total, f"Scoring cluster {cluster.get('cluster_id')} ({i+1}/{total})")
            
            # 1. Rule-based dimension calculation
            dimension_scores = {}
            dimension_reasoning = {}
            dimension_weights = {}
            missing_info = []
            
            for name, calc in {
                "frequency": FrequencyCalculator(vibe),
                "severity": SeverityCalculator(vibe),
                "segment_impact": SegmentImpactCalculator(vibe),
                "recency": RecencyCalculator(vibe),
                "business_relevance": BusinessRelevanceCalculator(vibe),
            }.items():
                try:
                    result = calc.calculate(
                        cluster_metadata=cluster,
                        vibe=vibe,
                        product_context={"name": cluster.get("product_name", "Unknown")}
                    )
                    dimension_scores[name] = result.score
                    dimension_reasoning[name] = result.reasoning
                    dimension_weights[name] = result.weight
                    if result.missing_data:
                        missing_info.append(f"{name}: {result.reasoning}")
                except Exception as e:
                    dimension_scores[name] = 1
                    dimension_reasoning[name] = f"Calculation error: {e}"
                    dimension_weights[name] = calc.weight
                    missing_info.append(f"{name}: Calculation failed")
            
            # 2. Get LLM recommendations (optional)
            llm_recommendations = {}
            llm_reasoning = {}
            llm_evidence = {}
            overall_rationale = ""
            llm_confidence = 0.0
            
            if advisor:
                try:
                    product_context = {
                        "name": clusters[0].get("product_name") if clusters else "Unknown",
                    }
                    advisor_result = LLMScoreAdvisorImpl(None, vibe).advise(
                        cluster_metadata=cluster,
                        vibe=vibe,
                        product_context={}
                    )
                    for rec in advisor_result.recommendations:
                        llm_recommendations[rec.dimension] = rec.score
                        llm_reasoning[rec.dimension] = rec.reasoning
                        llm_evidence[rec.dimension] = rec.evidence_refs
                    overall_rationale = advisor_result.overall_rationale
                    llm_confidence = advisor_result.confidence
                except Exception:
                    overall_rationale = "Rule-based scoring (LLM unavailable)"
                    llm_confidence = 0.0
            
            # 3. Combine reasoning (rule-based + LLM)
            combined_reasoning = {}
            for dim in dimension_scores.keys():
                rule_reason = dimension_reasoning.get(dim, "")
                llm_reason = llm_reasoning.get(dim, "")
                if llm_reason:
                    combined = f"Rule: {rule_reason}. LLM: {llm_reason}"
                else:
                    combined = f"Rule: {rule_reason}"
                combined_reasoning[dim] = combined
            
            # 4. Compute final score (deterministic Python)
            weighted_sum = sum(
                dimension_scores[dim] * dimension_weights[dim]
                for dim in dimension_scores
            )
            final_score = weighted_sum * 20
            
            # 5. Build result
            weights_used = {dim: calc.weight for dim, calc in {
                "frequency": FrequencyCalculator(vibe),
                "severity": SeverityCalculator(vibe),
                "segment_impact": SegmentImpactCalculator(vibe),
                "recency": RecencyCalculator(vibe),
                "business_relevance": BusinessRelevanceCalculator(vibe),
            }.items()}
            
            scored.append(OpportunityScore(
                cluster_id=cluster.get("cluster_id"),
                opportunity_score=round(final_score, 1),
                weighted_sum=round(weighted_sum, 4),
                dimension_scores=dimension_scores,
                dimension_reasoning=combined_reasoning,
                dimension_weights=dimension_weights,
                missing_information=missing_info,
                scoring_rationale=overall_rationale or "Rule-based scoring (LLM unavailable)",
                llm_confidence=llm_confidence,
                scoring_weights_used=weights_used,
            ))
        
        # Sort by score descending, then tie-break
        scored.sort(key=lambda x: (
            -x.opportunity_score,
            -x.dimension_scores.get("severity", 0),
            -x.dimension_scores.get("frequency", 0),
            x.dimension_reasoning.get("recency", ""),
        ))
        
        return ScoringResult(
            scores=scored,
            total_clusters=len(scored),
            duration_seconds=time.perf_counter() - start_time,
            metadata={
                "weights_used": {k: v for k, v in {
                    "frequency": 0.25,
                    "severity": 0.25,
                    "segment_impact": 0.20,
                    "recency": 0.10,
                    "business_relevance": 0.20,
                }.items()},
                "llm_used": False,
            }
        )


class FakePrioritizationEngine:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: "ScoringResult" = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    def score_clusters(self, clusters, product_id, vibe, llm_provider=None, progress_callback=None):
        self.recorded_calls.append({"n_clusters": len(clusters), "product_id": product_id})
        if self._fixed:
            return self._fixed
        # Default: create fake scores for each cluster
        scores = []
        for i, cluster in enumerate(clusters):
            scores.append(OpportunityScore(
                cluster_id=cluster.get("cluster_id", i+1),
                opportunity_score=80.0 - i * 5,
                weighted_sum=4.0 - i * 0.25,
                dimension_scores={"frequency": 4, "severity": 5, "segment_impact": 3, "recency": 4, "business_relevance": 4},
                dimension_reasoning={},
                dimension_weights={"frequency": 0.25, "severity": 0.25, "segment_impact": 0.20, "recency": 0.10, "business_relevance": 0.20},
                missing_information=[],
                scoring_rationale="Fake rationale",
                llm_confidence=0.0,
                scoring_weights_used={"frequency": 0.25, "severity": 0.25, "segment_impact": 0.20, "recency": 0.10, "business_relevance": 0.20},
            ))
        return ScoringResult(
            scores=scores,
            total_clusters=len(scores),
            duration_seconds=0.1,
            metadata={},
        )


class FakePrioritizationEngine:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: "ScoringResult" = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    def score_clusters(self, clusters, product_id, vibe, llm_provider=None, progress_callback=None):
        self.recorded_calls.append({"n_clusters": len(clusters), "product_id": product_id})
        if self._fixed:
            return self._fixed
        # Default: create fake scores for each cluster
        scores = []
        for i, cluster in enumerate(clusters):
            scores.append(OpportunityScore(
                cluster_id=cluster.get("cluster_id", i+1),
                opportunity_score=80.0 - i * 5,
                weighted_sum=4.0 - i * 0.25,
                dimension_scores={"frequency": 4, "severity": 5, "segment_impact": 3, "recency": 4, "business_relevance": 4},
                dimension_reasoning={},
                dimension_weights={"frequency": 0.25, "severity": 0.25, "segment_impact": 0.20, "recency": 0.10, "business_relevance": 0.20},
                missing_information=[],
                scoring_rationale="Fake rationale",
                llm_confidence=0.0,
                scoring_weights_used={"frequency": 0.25, "severity": 0.25, "segment_impact": 0.20, "recency": 0.10, "business_relevance": 0.20},
            ))
        return ScoringResult(
            scores=scores,
            total_clusters=len(scores),
            duration_seconds=0.1,
            metadata={},
        )