"""
Opportunity Scoring Engine.

Deterministic Python implementation of the PRD scoring formula:
- Weighted Score = Sum(dimension_score × dimension_weight)
- Opportunity Score = Weighted Score × 20 (range 20-100)

Each dimension scored 1-5 based on classified feedback and cluster metadata.
"""

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .models import (
    DimensionScores,
    MissingInformation,
    OpportunityScoringResult,
    ScoringContext,
    ScoringRationale,
    ScoringWeights,
    ClusterFeedbackSummary,
    MIN_DIMENSION_SCORE,
    MAX_DIMENSION_SCORE,
    MIN_OPPORTUNITY_SCORE,
    MAX_OPPORTUNITY_SCORE,
)


class ScoringEngine:
    """
    Deterministic opportunity scoring engine.
    
    Calculates scores for each dimension based on classified feedback
    and cluster metadata, then applies the PRD formula.
    """
    
    # Severity score mapping (from classification severity values)
    SEVERITY_TO_SCORE = {
        "low": 1,
        "medium": 2,
        "high": 4,
        "critical": 5,
    }
    
    # Sentiment influence on severity (negative = more severe)
    SENTIMENT_SEVERITY_BOOST = {
        "negative": 1,
        "mixed": 0.5,
        "neutral": 0,
        "positive": -0.5,
    }
    
    # Recency buckets (days since feedback)
    RECENCY_BUCKETS = [
        (30, 5),      # 0-30 days: 5
        (90, 4),      # 31-90 days: 4
        (180, 3),     # 91-180 days: 3
        (365, 2),     # 181-365 days: 2
        (float('inf'), 1),  # 365+ days: 1
    ]
    
    def __init__(
        self,
        weights: Optional[ScoringWeights] = None,
        default_segment: str = "unknown",
    ):
        """
        Initialize scoring engine.
        
        Args:
            weights: ScoringWeights instance (uses defaults if None)
            default_segment: Default segment for unknown segments
        """
        self.weights = weights or ScoringWeights(
            frequency=0.25,
            severity=0.25,
            segment_impact=0.20,
            recency=0.10,
            business_relevance=0.20,
        )
        self.default_segment = default_segment
    
    def calculate_all(self, context: ScoringContext) -> OpportunityScoringResult:
        """
        Calculate all dimension scores and final opportunity score.
        
        Args:
            context: ScoringContext with cluster summary and optional product/vibe
            
        Returns:
            OpportunityScoringResult with all scores and rationale
        """
        # Calculate each dimension score
        frequency_score = self._calculate_frequency(context)
        severity_score = self._calculate_severity(context)
        segment_impact_score = self._calculate_segment_impact(context)
        recency_score = self._calculate_recency(context)
        business_relevance_score = self._calculate_business_relevance(context)
        
        # Build dimension scores
        dimension_scores = DimensionScores(
            frequency=frequency_score,
            severity=severity_score,
            segment_impact=segment_impact_score,
            recency=recency_score,
            business_relevance=business_relevance_score,
        )
        
        # Calculate weighted score
        weighted_score = (
            frequency_score * self.weights.frequency +
            severity_score * self.weights.severity +
            segment_impact_score * self.weights.segment_impact +
            recency_score * self.weights.recency +
            business_relevance_score * self.weights.business_relevance
        )
        
        # Final opportunity score (Weighted Score × 20)
        opportunity_score = round(weighted_score * 20, 1)
        opportunity_score = max(MIN_OPPORTUNITY_SCORE, min(MAX_OPPORTUNITY_SCORE, opportunity_score))
        
        # Build rationale
        rationale = self._build_rationale(context, dimension_scores)
        
        # Identify missing information
        missing_info = self._identify_missing_information(context)
        
        return OpportunityScoringResult(
            cluster_id=context.cluster_summary.cluster_id,
            product_id=context.cluster_summary.product_id,
            dimension_scores=dimension_scores,
            scoring_weights=self.weights,
            weighted_score=round(weighted_score, 3),
            opportunity_score=opportunity_score,
            rationale=rationale,
            missing_information=missing_info,
        )
    
    def _calculate_frequency(self, context: ScoringContext) -> int:
        """
        Calculate frequency score (1-5) based on feedback count in cluster.
        
        Buckets based on absolute count:
        - 1-5 feedbacks: 1
        - 6-15 feedbacks: 2
        - 16-40 feedbacks: 3
        - 41-100 feedbacks: 4
        - 101+ feedbacks: 5
        """
        count = context.cluster_summary.feedback_count
        
        if count > 100:
            return 5
        elif count >= 41:
            return 4
        elif count >= 16:
            return 3
        elif count >= 6:
            return 2
        else:
            return 1
    
    def _calculate_severity(self, context: ScoringContext) -> int:
        """
        Calculate severity score (1-5) based on severity distribution.
        
        Uses weighted average of severity levels with sentiment boost.
        """
        severity_dist = context.cluster_summary.severity_distribution
        sentiment_dist = context.cluster_summary.sentiment_distribution
        
        if not severity_dist:
            return 1
        
        total = sum(severity_dist.values())
        if total == 0:
            return 1
        
        # Weighted average of severity scores
        weighted_sum = 0
        for severity, count in severity_dist.items():
            base_score = self.SEVERITY_TO_SCORE.get(severity.lower(), 2)
            weighted_sum += base_score * count
        
        avg_severity = weighted_sum / total
        
        # Apply sentiment boost
        sentiment_boost = 0
        for sentiment, count in sentiment_dist.items():
            boost = self.SENTIMENT_SEVERITY_BOOST.get(sentiment.lower(), 0)
            sentiment_boost += boost * (count / total)
        
        # Combine and clamp
        combined = avg_severity + sentiment_boost
        return max(MIN_DIMENSION_SCORE, min(MAX_DIMENSION_SCORE, round(combined)))
    
    def _calculate_segment_impact(self, context: ScoringContext) -> int:
        """
        Calculate segment impact score (1-5) based on segment diversity and size.
        
        Considers:
        - Number of unique segments affected
        - Size of largest segment (percentage)
        - Whether enterprise/key segments are affected
        """
        segment_dist = context.cluster_summary.segment_distribution
        
        if not segment_dist:
            return 1
        
        total = sum(segment_dist.values())
        if total == 0:
            return 1
        
        num_segments = len(segment_dist)
        largest_segment_pct = max(segment_dist.values()) / total
        
        # Base score from segment count
        if num_segments >= 5:
            segment_score = 5
        elif num_segments >= 3:
            segment_score = 4
        elif num_segments >= 2:
            segment_score = 3
        else:
            segment_score = 2
        
        # Adjust for concentration (more concentrated = higher impact for that segment)
        if largest_segment_pct > 0.7:
            segment_score = min(MAX_DIMENSION_SCORE, segment_score + 1)
        elif largest_segment_pct < 0.3:
            segment_score = max(MIN_DIMENSION_SCORE, segment_score - 1)
        
        return segment_score
    
    def _calculate_recency(self, context: ScoringContext) -> int:
        """
        Calculate recency score (1-5) based on feedback dates.
        
        Uses the most recent feedback date in the cluster.
        """
        date_range = context.cluster_summary.date_range
        
        if not date_range or "max_date" not in date_range:
            return 1
        
        max_date = date_range["max_date"]
        if isinstance(max_date, str):
            try:
                max_date = datetime.fromisoformat(max_date.replace('Z', '+00:00'))
            except ValueError:
                return 1
        
        if not isinstance(max_date, datetime):
            return 1
        
        days_ago = (datetime.utcnow() - max_date.replace(tzinfo=None)).days
        
        for threshold, score in self.RECENCY_BUCKETS:
            if days_ago <= threshold:
                return score
        
        return 1
    
    def _calculate_business_relevance(self, context: ScoringContext) -> int:
        """
        Calculate business relevance score (1-5) based on categories and actionability.
        
        Considers:
        - Category importance (reliability, data_accuracy = higher)
        - Actionability of feedback
        - Confidence of classifications
        """
        cat_dist = context.cluster_summary.category_distribution
        avg_confidence = context.cluster_summary.avg_confidence
        
        if not cat_dist:
            return 1
        
        # Category importance weights (higher = more business critical)
        category_importance = {
            "reliability_downtime": 5,
            "data_accuracy": 5,
            "performance_speed": 4,
            "integration_issues": 4,
            "security": 5,
            "billing_payments": 4,
            "feature_usability": 3,
            "reporting_analytics": 3,
            "user_onboarding": 3,
            "feature_request": 2,
            "pricing_value": 2,
            "customer_support": 3,
            "other_unclear": 1,
        }
        
        total = sum(cat_dist.values())
        if total == 0:
            return 1
        
        # Weighted average of category importance
        weighted_sum = 0
        for cat, count in cat_dist.items():
            importance = category_importance.get(cat.lower(), 2)
            weighted_sum += importance * count
        
        base_score = weighted_sum / total
        
        # Adjust for confidence (low confidence = less reliable = lower relevance)
        if avg_confidence < 0.5:
            base_score = max(MIN_DIMENSION_SCORE, base_score - 1)
        elif avg_confidence > 0.8:
            base_score = min(MAX_DIMENSION_SCORE, base_score + 0.5)
        
        return max(MIN_DIMENSION_SCORE, min(MAX_DIMENSION_SCORE, round(base_score)))
    
    def _build_rationale(
        self, 
        context: ScoringContext, 
        scores: DimensionScores
    ) -> ScoringRationale:
        """Build human-readable rationale for each dimension score."""
        
        summary = context.cluster_summary
        
        freq_rationale = (
            f"Cluster contains {summary.feedback_count} feedback items. "
            f"Frequency score {scores.frequency}/5 based on count thresholds "
            f"(1-5:1, 6-15:2, 16-40:3, 41-100:4, 100+:5)."
        )
        
        sev_dist = summary.severity_distribution
        sev_details = ", ".join(f"{k}:{v}" for k, v in sev_dist.items())
        sev_rationale = (
            f"Severity distribution: {sev_details or 'none'}. "
            f"Score {scores.severity}/5 from weighted average of severity levels "
            f"(low=1, medium=2, high=4, critical=5) with sentiment boost."
        )
        
        seg_dist = summary.segment_distribution
        seg_details = ", ".join(f"{k}:{v}" for k, v in seg_dist.items())
        if seg_dist:
            largest_pct = max(seg_dist.values()) / sum(seg_dist.values()) * 100
            conc_detail = f"largest segment: {largest_pct:.0f}% of feedback"
        else:
            conc_detail = "no segment data"
        seg_rationale = (
            f"Customer segments affected: {seg_details or 'unknown'}. "
            f"Score {scores.segment_impact}/5 based on segment count "
            f"and concentration ({conc_detail})."
        )
        
        date_range = summary.date_range
        recency_details = "no dates available"
        if date_range and "max_date" in date_range:
            max_date = date_range["max_date"]
            if isinstance(max_date, str):
                try:
                    max_date = datetime.fromisoformat(max_date.replace('Z', '+00:00'))
                except ValueError:
                    max_date = None
            if isinstance(max_date, datetime):
                days_ago = (datetime.utcnow() - max_date.replace(tzinfo=None)).days
                recency_details = f"most recent feedback {days_ago} days ago"
        rec_rationale = (
            f"Recency: {recency_details}. "
            f"Score {scores.recency}/5 from recency buckets "
            f"(0-30d:5, 31-90d:4, 91-180d:3, 181-365d:2, 365+d:1)."
        )
        
        cat_dist = summary.category_distribution
        cat_details = ", ".join(f"{k}:{v}" for k, v in cat_dist.items())
        biz_rationale = (
            f"Primary categories: {cat_details or 'none'}. "
            f"Score {scores.business_relevance}/5 from category importance weights "
            f"(reliability=5, data_accuracy=5, performance=4, integration=4, "
            f"usability=3, onboarding=3, support=3, requests=2, pricing=2, other=1) "
            f"adjusted by avg classification confidence ({summary.avg_confidence:.2f})."
        )
        
        return ScoringRationale(
            frequency=freq_rationale,
            severity=sev_rationale,
            segment_impact=seg_rationale,
            recency=rec_rationale,
            business_relevance=biz_rationale,
        )
    
    def _identify_missing_information(self, context: ScoringContext) -> List[MissingInformation]:
        """Identify missing or low-quality data that affects scoring confidence."""
        missing = []
        summary = context.cluster_summary
        
        if not summary.segment_distribution:
            missing.append(MissingInformation(
                dimension="segment_impact",
                detail="No customer segment data available for feedback items",
                impact="high"
            ))
        elif sum(summary.segment_distribution.values()) == 0:
            missing.append(MissingInformation(
                dimension="segment_impact",
                detail="Segment data exists but all counts are zero",
                impact="high"
            ))
        
        if not summary.date_range or "max_date" not in summary.date_range:
            missing.append(MissingInformation(
                dimension="recency",
                detail="No feedback dates available for recency calculation",
                impact="medium"
            ))
        
        if summary.avg_confidence < 0.5:
            missing.append(MissingInformation(
                dimension="business_relevance",
                detail=f"Low average classification confidence ({summary.avg_confidence:.2f}) reduces scoring reliability",
                impact="medium"
            ))
        
        if summary.feedback_count < 5:
            missing.append(MissingInformation(
                dimension="frequency",
                detail=f"Only {summary.feedback_count} feedback items in cluster; frequency score may not be representative",
                impact="high"
            ))
        
        return missing