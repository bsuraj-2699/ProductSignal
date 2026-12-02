"""
LLM-based score rationale generator for Opportunity Scoring.

Provides LLM-based dimension score recommendations with evidence citations.
"""

import json
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from productsignal.llm.base import LLMProvider, LLMProviderError, LLMTimeoutError, LLMConnectionError
from productsignal.config import ProductVibe
from productsignal.prioritization.dimensions import DimensionCalculator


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
    recommendations: List["DimensionRecommendation"]
    overall_rationale: str            # High-level summary
    confidence: float                 # 0-1, LLM's confidence in its recommendations


class LLMScoreAdvisorError(Exception):
    """Raised when LLM score advisor fails."""
    pass


# Prompt version for traceability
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


class LLMScoreAdvisor:
    """LLM-based score rationale generator using existing LLMProvider infrastructure."""
    
    def __init__(self, provider: "LLMProvider", vibe: "ProductVibe"):
        self._provider = provider
        self._vibe = vibe
    
    def advise(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "ScoreAdvisorResult":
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
        if not cluster_metadata:
            raise ValueError("cluster_metadata cannot be empty")
        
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
        except Exception as e:
            raise LLMAdvisorError(f"LLM provider error: {e}") from e
        
        # Parse JSON
        try:
            data = json.loads(response.text)
        except json.JSONDecodeError as e:
            raise LLMAdvisorError(f"Invalid JSON from LLM: {e}") from e
        
        # Validate structure
        recommendations = data.get("recommendations", [])
        if len(recommendations) != 5:
            raise ValueError(f"Expected 5 recommendations, got {len(recommendations)}")
        
        # Validate each recommendation
        dims_seen = set()
        for rec in recommendations:
            dim = rec.get("dimension")
            score = rec.get("score")
            if dim not in {"frequency", "severity", "segment_impact", "recency", "business_relevance"}:
                raise ValueError(f"Invalid dimension: {dim}")
            if not isinstance(score, int) or not 1 <= score <= 5:
                raise ValueError(f"Invalid score for {dim}: {score}")
            dims_seen.add(dim)
        
        if dims_seen != {"frequency", "severity", "segment_impact", "recency", "business_relevance"}:
            raise ValueError(f"Missing dimensions: {dims_seen}")
        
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


class LLMAdvisorError(Exception):
    """Raised when LLM score advisor fails."""
    pass


# Prompt version for traceability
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


# Import here to avoid circular imports
from typing import Dict, Any, List, Optional
import json
from dataclasses import dataclass

@dataclass(frozen=True)
class DimensionRecommendation:
    """LLM's recommended score for one dimension."""
    dimension: str
    score: int
    reasoning: str
    evidence_refs: List[str]


@dataclass(frozen=True)
class ScoreAdvisorResult:
    """Complete LLM scoring advisory result."""
    recommendations: List["DimensionRecommendation"]
    overall_rationale: str
    confidence: float


class LLMAdvisorError(Exception):
    """Raised when LLM score advisor fails."""
    pass


class FakeScoreAdvisor:
    """Deterministic fake for unit tests."""
    
    def __init__(self, fixed_result: "ScoreAdvisorResult" = None):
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


class LLMScoreAdvisorImpl:
    """LLM-based score rationale generator using existing LLMProvider infrastructure."""
    
    def __init__(self, provider: "LLMProvider", vibe: "ProductVibe"):
        self._provider = provider
        self._vibe = vibe
    
    def advise(
        self,
        cluster_metadata: Dict[str, Any],
        vibe: "ProductVibe",
        product_context: Optional[Dict[str, Any]] = None
    ) -> "ScoreAdvisorResult":
        """
        Generate a problem title and description from representative feedback.
        
        Args:
            cluster_metadata: Dict with cluster data (same as DimensionCalculator)
            vibe: Active ProductVibe with analytical focus, categories, etc.
            product_context: Product context (name, key_features, target_customers, use_case)
            
        Returns:
            ScoreAdvisorResult with 5 dimension recommendations + overall rationale
            
        Raises:
            LLMAdvisorError: If LLM call fails or output invalid
        """
        if not cluster_metadata:
            raise LLMAdvisorError("No cluster metadata provided")
        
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


# Forward references
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

@dataclass(frozen=True)
class ScoreAdvisorResult:
    """Complete LLM scoring advisory result."""
    recommendations: List["DimensionRecommendation"]
    overall_rationale: str
    confidence: float


@dataclass(frozen=True)
class DimensionRecommendation:
    """LLM's recommended score for one dimension."""
    dimension: str
    score: int
    reasoning: str
    evidence_refs: List[str]