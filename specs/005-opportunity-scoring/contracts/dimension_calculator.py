# Contract: DimensionCalculator

**Feature**: Opportunity Scoring  
**Protocol**: Python typing.Protocol  
**Purpose**: Abstract dimension score calculation for testability and extensibility

```python
from typing import Protocol, Dict, Any, Optional
from dataclasses import dataclass

@dataclass(frozen=True)
class DimensionScore:
    """Result of dimension score calculation."""
    score: int                    # 1-5
    reasoning: str                # Explanation of how score was derived
    raw_input: Any                # The cluster metadata value used
    weight: float                 # Dimension weight from vibe config
    missing_data: bool            # True if input data was missing/insufficient
    evidence_refs: list[str]      # References to supporting data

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
        vibe: 'ProductVibe',
        product_context: Optional[Dict[str, Any]] = None
    ) -> DimensionScore:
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
```

### Implementation: `FrequencyCalculator`

**Location**: `src/productsignal/prioritization/dimensions.py`

```python
class FrequencyCalculator:
    """Calculates frequency score from feedback count."""
    
    def __init__(self, vibe: ProductVibe):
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
    
    def calculate(self, cluster_metadata, vibe, product_context=None):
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
```

### Implementation: `SeverityCalculator`

```python
class SeverityCalculator:
    """Calculates severity score from severity distribution."""
    
    SEVERITY_WEIGHTS = {
        "critical": 5,
        "high": 4,
        "medium": 3,
        "low": 2,
        "none": 1,
    }
    
    def __init__(self, vibe: ProductVibe):
        self._vibe = vibe
    
    @property
    def dimension_name(self) -> str:
        return "severity"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.severity
    
    def calculate(self, cluster_metadata, vibe, product_context=None):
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
```

### Implementation: `SegmentImpactCalculator`

```python
class SegmentImpactCalculator:
    """Calculates segment impact score from segment distribution."""
    
    def __init__(self, vibe: ProductVibe):
        self._vibe = vibe
        self._high_value_segments = set(
            getattr(vibe.scoring, 'high_value_segments', ["enterprise", "strategic"])
        )
    
    @property
    def dimension_name(self) -> str:
        return "segment_impact"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.segment_impact
    
    def calculate(self, cluster_metadata, vibe, product_context=None):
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
```

### Implementation: `RecencyCalculator`

```python
from datetime import datetime, timezone

class RecencyCalculator:
    """Calculates recency score from observation dates."""
    
    def __init__(self, vibe: ProductVibe):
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
    
    def calculate(self, cluster_metadata, vibe, product_context=None):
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
```

### Implementation: `BusinessRelevanceCalculator`

```python
class BusinessRelevanceCalculator:
    """Calculates business relevance score from product areas and context."""
    
    def __init__(self, vibe: ProductVibe):
        self._vibe = vibe
    
    @property
    def dimension_name(self) -> str:
        return "business_relevance"
    
    @property
    def weight(self) -> float:
        return self._vibe.scoring_weights.business_relevance
    
    def calculate(self, cluster_metadata, vibe, product_context=None):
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
```

---

## 2. LLM Score Advisor Contract

```python
from typing import Protocol, List, Dict, Any, Optional
from dataclasses import dataclass
from productsignal.config import ProductVibe
from productsignal.llm.base import LLMProvider

@dataclass(frozen=True)
class DimensionRecommendation:
    """LLM's recommended score for one dimension."""
    dimension: str                    # frequency, severity, segment_impact, recency, business_relevance
    score: int                        # 1-5
    reasoning: str                    # Explanation grounded in cluster metadata
    evidence_refs: List[str]          # References to specific metadata supporting this score

@dataclass(frozen=True)
class ScoreAdvisorResult:
    """Complete LLM scoring advisory result."""
    recommendations: List[DimensionRecommendation]
    overall_rationale: str            # High-level summary
    confidence: float                 # 0-1, LLM's confidence in its recommendations

class LLMScoreAdvisor(Protocol):
    """Contract for LLM-based score recommendations."""
    
    def advise(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: ProductVibe,
        product_context: Optional[Dict[str, Any]] = None
    ) -> ScoreAdvisorResult:
        """
        Get LLM recommendations for dimension scores.
        
        Args:
            cluster_metadata: Dict with cluster data (same as DimensionCalculator)
            vibe: Active ProductVibe with analytical focus, categories, etc.
            product_context: Product context (name, key_features, target_customers, use_case)
            
        Returns:
            ScoreAdvisorResult with 5 dimension recommendations + overall rationale
            
        Raises:
            LLMAdvisorError: If LLM call fails or output invalid
        """
        ...

class LLMAdvisorError(Exception):
    """Raised when LLM score advisor fails."""
    pass
```

### Implementation: `LLMScoreAdvisorImpl`

```python
import json
from productsignal.llm.base import LLMProvider, LLMProviderError, LLMTimeoutError, LLMConnectionError
from productsignal.config import ProductVibe

ADVISOR_PROMPT_VERSION = "advisor-v1"

SYSTEM_PROMPT = """You are a product prioritization analyst. Given cluster metadata, recommend dimension scores (1-5) with evidence-based reasoning.

RULES:
- Scores must be integers 1-5
- Reasoning must be grounded ONLY in the provided metadata
- Do NOT invent features, segments, metrics, or causes not in the data
- Evidence refs must reference specific metadata fields (e.g., "feedback_count=50", "severity_distribution.high=30")
- Output JSON only with exact structure specified

OUTPUT FORMAT (JSON only):
{
  "recommendations": [
    {"dimension": "frequency", "score": 4, "reasoning": "...", "evidence_refs": ["feedback_count=50"]},
    {"dimension": "severity", "score": 5, "reasoning": "...", "evidence_refs": ["severity_distribution.high=30"]},
    {"dimension": "segment_impact", "score": 3, "reasoning": "...", "evidence_refs": ["segment_distribution.enterprise=40"]},
    {"dimension": "recency", "score": 4, "reasoning": "...", "evidence_refs": ["last_observed_at=2024-01-15"]},
    {"dimension": "business_relevance", "score": 4, "reasoning": "...", "evidence_refs": ["related_product_areas=dashboard,reports"]}
  ],
  "overall_rationale": "Cluster represents a high-priority performance issue affecting enterprise customers...",
  "confidence": 0.85
}"""

USER_PROMPT_TEMPLATE = """ANALYTICAL FOCUS: {analytical_focus}

CLUSTER METADATA:
- Feedback Count: {feedback_count}
- Severity Distribution: {severity_distribution}
- Segment Distribution: {segment_distribution}
- First Observed: {first_observed_at}
- Last Observed: {last_observed_at}
- Related Product Areas: {related_product_areas}
- Cluster Confidence: {cluster_confidence}

PRODUCT CONTEXT:
- Product: {product_name}
- Key Features: {key_features}
- Target Customers: {target_customers}
- Primary Use Case: {primary_use_case}

Recommend scores (1-5) for each dimension with reasoning grounded in the metadata above.
Respond with JSON only."""

class LLMScoreAdvisorImpl:
    def __init__(self, provider: LLMProvider, vibe: ProductVibe):
        self._provider = provider
        self._vibe = vibe
    
    def advise(self, cluster_metadata, vibe, product_context=None):
        # Limit metadata size
        safe_metadata = {k: v for k, v in cluster_metadata.items() if v is not None}
        
        # Format prompt
        analytical_focus = ", ".join(vibe.analytical_focus)
        
        user_prompt = USER_PROMPT_TEMPLATE.format(
            analytical_focus=analytical_focus,
            feedback_count=safe_metadata.get("feedback_count", 0),
            severity_distribution=safe_metadata.get("severity_distribution", {}),
            segment_distribution=safe_metadata.get("segment_distribution", {}),
            first_observed_at=safe_metadata.get("first_observed_at", "N/A"),
            last_observed_at=safe_metadata.get("last_observed_at", "N/A"),
            related_product_areas=safe_metadata.get("related_product_areas", []),
            cluster_confidence=safe_metadata.get("cluster_confidence", 0.0),
            product_name=product_context.get("name", "Unknown") if product_context else "Unknown",
            key_features=product_context.get("key_features", []) if product_context else [],
            target_customers=product_context.get("target_customers", "Unknown") if product_context else "Unknown",
            primary_use_case=product_context.get("primary_use_case", "Unknown") if product_context else "Unknown",
        )
        
        try:
            response = self._provider.generate(
                user_prompt,
                system_prompt=SYSTEM_PROMPT,
                temperature=0.1,
                timeout_seconds=30.0,
            )
        except (LLMProviderError, LLMTimeoutError, LLMConnectionError) as e:
            raise LLMAdvisorError(f"LLM provider error: {e}") from e
        
        # Parse JSON
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError as e:
            raise LLMAdvisorError(f"Invalid JSON from LLM: {e}") from e
        
        # Validate structure
        recommendations = data.get("recommendations", [])
        if len(recommendations) != 5:
            raise LLMAdvisorError(f"Expected 5 recommendations, got {len(recommendations)}")
        
        # Validate each recommendation
        dims_seen = set()
        for rec in recommendations:
            dim = rec.get("dimension")
            score = rec.get("score")
            if dim not in {"frequency", "severity", "segment_impact", "recency", "business_relevance"}:
                raise LLMAdvisorError(f"Invalid dimension: {dim}")
            if not isinstance(score, int) or not 1 <= score <= 5:
                raise LLMAdvisorError(f"Invalid score for {dim}: {score}")
            dims_seen.add(dim)
        
        if dims_seen != {"frequency", "severity", "segment_impact", "recency", "business_relevance"}:
            raise LLMAdvisorError(f"Missing dimensions: {dims_seen}")
        
        # Build result
        recommendations = [
            DimensionRecommendation(
                dimension=r["dimension"],
                score=r["score"],
                reasoning=r.get("reasoning", ""),
                evidence_refs=r.get("evidence_refs", [])
            )
            for r in recommendations
        ]
        
        return ScoreAdvisorResult(
            recommendations=recommendations,
            overall_rationale=data.get("overall_rationale", ""),
            confidence=min(1.0, max(0.0, float(data.get("confidence", 0.5))))
        )
```

### Test Contract (Fake Advisor)

```python
class FakeLLMScoreAdvisor:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: ScoreAdvisorResult = None):
        self._fixed = fixed_result
        self.recorded_calls: List[Dict] = []
    
    def advise(self, cluster_metadata, vibe, product_context=None):
        self.recorded_calls.append({
            "n_samples": len(cluster_metadata.get("feedback_count", [])) if isinstance(cluster_metadata.get("feedback_count"), list) else 1,
            "has_severity": bool(cluster_metadata.get("severity_distribution")),
            "has_segments": bool(cluster_metadata.get("segment_distribution")),
        })
        if self._fixed:
            return self._fixed
        # Default: recommend scores matching rule-based calculators
        return ScoreAdvisorResult(
            recommendations=[
                DimensionRecommendation("frequency", 4, "Rule-based: count in range", ["feedback_count=50"]),
                DimensionRecommendation("severity", 5, "Rule-based: weighted avg", ["severity_distribution.high=30"]),
                DimensionRecommendation("segment_impact", 3, "Rule-based: segment proportion", ["segment_distribution.enterprise=40"]),
                DimensionRecommendation("recency", 4, "Rule-based: days since", ["last_observed_at=2024-01-15"]),
                DimensionRecommendation("business_relevance", 4, "Rule-based: area overlap", ["related_product_areas=dashboard"]),
            ],
            overall_rationale="High-priority performance issue affecting enterprise customers",
            confidence=0.9
        )
```

### Error Classes

```python
class LLMAdvisorError(Exception):
    """Raised when LLM score advisor fails."""
    pass
```