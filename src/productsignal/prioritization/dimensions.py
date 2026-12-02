"""
Dimension calculators for Opportunity Scoring.

Implements the 5 dimension calculators that compute scores (1-5) from cluster metadata
using deterministic rules based on cluster metadata.
"""

from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from typing import Protocol
from productsignal.config import ProductVibe
import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class DimensionScore:
    """Result of dimension score calculation."""
    score: int                    # 1-5
    reasoning: str                # Explanation of how score was derived
    raw_input: Any                # The cluster metadata value used
    weight: float                 # Dimension weight from vibe config
    missing_data: bool            # True if input data was missing/insufficient
    evidence_refs: List[str]      # References to supporting data


class DimensionCalculator(Protocol):
    """Contract for calculating a single dimension score."""
    
    @property
    def dimension_name(self) -> str:
        """Dimension identifier (e.g., 'frequency', 'severity')."""
        ...
    
    @property
    def weight(self) -> float:
        """Dimension weight from vibe config."""
        ...
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        """
        Calculate dimension score from cluster metadata.
        
        Args:
            cluster_metadata: Dict with keys:
                - feedback_count: int
                - severity_distribution: Dict[str, int] (e.g., {"high": 30, "medium": 20})
                - segment_distribution: Dict[str, int] (e.g., {"enterprise": 40, "smb": 10})
                - first_observed_at: Optional[str] (ISO format)
                - last_observed_at: Optional[str] (ISO format)
                - related_product_areas: List[str]
                - cluster_confidence: float
            vibe: Active ProductVibe with scoring config
            product_context: Optional product context (key_features, target_customers, etc.)
            
        Returns:
            DimensionScore with score (1-5), reasoning, and metadata
            
        Raises:
            DimensionCalculationError: If calculation fails
        """
        ...


class DimensionCalculationError(Exception):
    """Raised when dimension calculation fails."""
    pass


class FrequencyCalculator:
    """Calculates frequency score from feedback count."""
    
    def __init__(self, vibe: "ProductVibe"):
        self._vibe = vibe
        # Thresholds from vibe config or defaults
        thresholds = getattr(vibe.scoring, 'frequency_thresholds', None)
        self._thresholds = thresholds or {
            1: (1, 2),      # 1-2 feedback
            2: (3, 5),      # 3-5 feedback
            3: (6, 15),     # 6-15 feedback
            4: (16, 40),    # 16-40 feedback
            5: (41, float('inf')),  # 41+ feedback
        }
    
    @property
    def dimension_name(self) -> str:
        return "frequency"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.frequency
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        count = cluster_metadata.get("feedback_count", 0)
        
        if count <= 0:
            return DimensionScore(
                score=1,
                reasoning="No feedback records in cluster",
                raw_input=count,
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        # Find matching threshold
        for score, (min_c, max_c) in self._thresholds.items():
            if min_c <= count <= max_c:
                return DimensionScore(
                    score=score,
                    reasoning=f"Feedback count {count} falls in {min_c}-{max_c} range",
                    raw_input=count,
                    weight=self.weight,
                    missing_data=False,
                    evidence_refs=[f"feedback_count={count}"]
                )
        
        # Default to highest if beyond all thresholds
        return DimensionScore(
            score=5,
            reasoning=f"Feedback count {count} exceeds maximum threshold",
            raw_input=count,
            weight=self.weight,
            missing_data=False,
            evidence_refs=[f"feedback_count={count}"]
        )


class SeverityCalculator:
    """Calculates severity score from severity distribution."""
    
    SEVERITY_WEIGHTS = {
        "critical": 5,
        "high": 4,
        "medium": 3,
        "low": 2,
        "none": 1,
    }
    
    def __init__(self, vibe: "ProductVibe"):
        self._vibe = vibe
    
    @property
    def dimension_name(self) -> str:
        return "severity"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.severity
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        dist = cluster_metadata.get("severity_distribution") or {}
        
        if not dist:
            return DimensionScore(
                score=1,
                reasoning="No severity distribution available",
                raw_input={},
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        total = sum(dist.values())
        if total == 0:
            return DimensionScore(
                score=1,
                reasoning="Severity distribution has zero total count",
                raw_input=dist,
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        # Weighted average
        weighted_sum = sum(
            count * self.SEVERITY_WEIGHTS.get(sev.lower(), 1)
            for sev, count in dist.items()
        )
        avg = weighted_sum / total
        score = max(1, min(5, round(avg)))
        
        return DimensionScore(
            score=score,
            reasoning=f"Weighted severity average: {avg:.2f} → {score} (distribution: {dist})",
            raw_input=dist,
            weight=self.weight,
            missing_data=False,
            evidence_refs=[f"severity_distribution={dist}"]
        )


class SegmentImpactCalculator:
    """Calculates segment impact score from segment distribution."""
    
    def __init__(self, vibe: "ProductVibe"):
        self._vibe = vibe
        # High-value segments from product context or vibe config
        self._high_value_segments = set(
            getattr(vibe.scoring, 'high_value_segments', ["enterprise", "strategic"])
        )
    
    @property
    def dimension_name(self) -> str:
        return "segment_impact"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.segment_impact
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        dist = cluster_metadata.get("segment_distribution") or {}
        
        if not dist:
            return DimensionScore(
                score=1,
                reasoning="No segment distribution available",
                raw_input={},
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        total = sum(dist.values())
        if total == 0:
            return DimensionScore(
                score=1,
                reasoning="Segment distribution has zero total count",
                raw_input=dist,
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        # Calculate high-value segment proportion
        high_value_count = sum(
            count for seg, count in dist.items()
            if seg.lower() in self._high_value_segments
        )
        proportion = high_value_count / total
        
        # Map proportion to 1-5
        if proportion >= 0.7:
            score = 5
        elif proportion >= 0.5:
            score = 4
        elif proportion >= 0.3:
            score = 3
        elif proportion > 0:
            score = 2
        else:
            score = 1
        
        return DimensionScore(
            score=score,
            reasoning=f"High-value segment proportion: {proportion:.1%} → {score} (distribution: {dist})",
            raw_input=dist,
            weight=self.weight,
            missing_data=False,
            evidence_refs=[f"segment_distribution={dist}"]
        )


class RecencyCalculator:
    """Calculates recency score from observation dates."""
    
    def __init__(self, vibe: "ProductVibe"):
        self._vibe = vibe
        thresholds = getattr(vibe.scoring, 'recency_thresholds', None)
        self._thresholds = thresholds or {
            5: (0, 7),      # 0-7 days
            4: (8, 30),     # 8-30 days
            3: (31, 90),    # 31-90 days
            2: (91, 180),   # 91-180 days
            1: (181, float('inf')),  # 181+ days
        }
    
    @property
    def dimension_name(self) -> str:
        return "recency"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.recency
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        last_obs_str = cluster_metadata.get("last_observed_at")
        first_obs_str = cluster_metadata.get("first_observed_at")
        
        if not last_obs_str:
            return DimensionScore(
                score=3,  # Neutral default
                reasoning="No observation dates available",
                raw_input={"last_observed_at": None, "first_observed_at": first_obs_str},
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        try:
            last_obs = datetime.fromisoformat(last_obs_str.replace('Z', '+00:00'))
            now = datetime.now(timezone.utc)
            if last_obs.tzinfo is None:
                last_obs = last_obs.replace(tzinfo=timezone.utc)
            days_since = (now - last_obs).days
        except Exception:
            return DimensionScore(
                score=3,
                reasoning=f"Could not parse last_observed_at: {last_obs_str}",
                raw_input={"last_observed_at": last_obs_str},
                weight=self.weight,
                missing_data=True,
                evidence_refs=[]
            )
        
        for score, (min_d, max_d) in self._thresholds.items():
            if min_d <= days_since <= max_d:
                return DimensionScore(
                    score=score,
                    reasoning=f"Last observed {days_since} days ago → {score}",
                    raw_input={"days_since": days_since, "last_observed_at": last_obs_str},
                    weight=self.weight,
                    missing_data=False,
                    evidence_refs=[f"last_observed_at={last_obs_str}"]
                )
        
        return DimensionScore(
            score=1,
            reasoning=f"Last observed {days_since} days ago → 1",
            raw_input={"days_since": days_since},
            weight=self.weight,
            missing_data=False,
            evidence_refs=[f"last_observed_at={last_obs_str}"]
        )


class BusinessRelevanceCalculator:
    """Calculates business relevance score from product areas and context."""
    
    def __init__(self, vibe: "ProductVibe"):
        self._vibe = vibe
    
    @property
    def dimension_name(self) -> str:
        return "business_relevance"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.business_relevance
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        product_areas = cluster_metadata.get("related_product_areas") or []
        confidence = cluster_metadata.get("cluster_confidence", 0.0)
        
        # Factor 1: Product area overlap (40%)
        area_score = 1
        if product_context and product_context.get("key_features"):
            key_features = set(f.lower() for f in product_context["key_features"])
            cluster_areas = set(a.lower() for a in product_areas)
            overlap = len(key_features & cluster_areas)
            total_key = len(key_features)
            if total_key > 0:
                overlap_ratio = overlap / total_key
                if overlap_ratio >= 0.7:
                    area_score = 5
                elif overlap_ratio >= 0.5:
                    area_score = 4
                elif overlap_ratio >= 0.3:
                    area_score = 3
                elif overlap_ratio > 0:
                    area_score = 2
                else:
                    area_score = 1
        
        # Factor 2: Cluster confidence (30%)
        if confidence >= 0.8:
            conf_score = 5
        elif confidence >= 0.6:
            conf_score = 4
        elif confidence >= 0.4:
            conf_score = 3
        elif confidence >= 0.2:
            conf_score = 2
        else:
            conf_score = 1
        
        # Factor 3: Strategic alignment (30%) - simplified
        # In practice, this could use product_context primary_use_case matching
        strategic_score = 3  # Default neutral
        
        # Weighted combination
        final_score = round(0.4 * area_score + 0.3 * conf_score + 0.3 * strategic_score)
        final_score = max(1, min(5, final_score))
        
        missing = not product_areas
        return DimensionScore(
            score=final_score,
            reasoning=f"Area overlap: {area_score}/5, Confidence: {conf_score}/5, Strategic: {strategic_score}/5",
            raw_input={"product_areas": product_areas, "confidence": confidence},
            weight=self.weight,
            missing_data=missing,
            evidence_refs=[f"related_product_areas={product_areas}", f"cluster_confidence={confidence}"]
        )


class FakeDimensionCalculator:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: "DimensionScore" = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    @property
    def dimension_name(self) -> str:
        return "fake"
    
    @property
    def weight(self) -> float:
        return 0.2
    
    def calculate(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "DimensionScore":
        self.recorded_calls.append({
            "keys": list(cluster_metadata.keys()),
        })
        if self._fixed:
            return self._fixed
        return DimensionScore(
            score=3,
            reasoning="Fake calculator default",
            raw_input={},
            weight=0.2,
            missing_data=False,
            evidence_refs=[]
        )