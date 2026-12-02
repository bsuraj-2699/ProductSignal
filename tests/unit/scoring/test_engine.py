"""
Tests for the Opportunity Scoring Engine.

Tests the deterministic scoring logic for each dimension and the final
opportunity score calculation per the PRD formula.
"""

import pytest
from datetime import datetime, timedelta

from productsignal.scoring.engine import ScoringEngine
from productsignal.scoring.models import (
    ScoringWeights,
    ScoringRationale,
    ClusterFeedbackSummary,
    ScoringContext,
    DimensionScores,
    MIN_DIMENSION_SCORE,
    MAX_DIMENSION_SCORE,
    MIN_OPPORTUNITY_SCORE,
    MAX_OPPORTUNITY_SCORE,
)


class TestScoringEngine:
    """Tests for ScoringEngine class."""
    
    @pytest.fixture
    def engine(self):
        """Default scoring engine with PRD weights."""
        return ScoringEngine()
    
    @pytest.fixture
    def custom_weights(self):
        """Custom weights for testing."""
        return ScoringWeights(
            frequency=0.30,
            severity=0.30,
            segment_impact=0.20,
            recency=0.10,
            business_relevance=0.10,
        )
    
    @pytest.fixture
    def sample_cluster_summary(self):
        """Sample cluster feedback summary for testing."""
        return ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=25,
            category_distribution={
                "reliability_downtime": 10,
                "performance_speed": 8,
                "feature_usability": 7,
            },
            severity_distribution={
                "low": 5,
                "medium": 10,
                "high": 8,
                "critical": 2,
            },
            sentiment_distribution={
                "negative": 15,
                "mixed": 5,
                "neutral": 3,
                "positive": 2,
            },
            segment_distribution={
                "enterprise": 15,
                "smb": 8,
                "startup": 2,
            },
            date_range={
                "min_date": datetime.utcnow() - timedelta(days=180),
                "max_date": datetime.utcnow() - timedelta(days=5),
            },
            avg_confidence=0.75,
            source_distribution={
                "support_ticket": 20,
                "app_review": 5,
            },
            evidence_quotes=["quote1", "quote2"],
        )
    
    def test_engine_initialization_default_weights(self, engine):
        """Test engine initializes with PRD default weights."""
        assert engine.weights.frequency == 0.25
        assert engine.weights.severity == 0.25
        assert engine.weights.segment_impact == 0.20
        assert engine.weights.recency == 0.10
        assert engine.weights.business_relevance == 0.20
    
    def test_engine_initialization_custom_weights(self, custom_weights):
        """Test engine initializes with custom weights."""
        engine = ScoringEngine(weights=custom_weights)
        assert engine.weights.frequency == 0.30
        assert engine.weights.severity == 0.30
    
    def test_calculate_all_returns_valid_result(self, engine, sample_cluster_summary):
        """Test calculate_all returns valid OpportunityScoringResult."""
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result = engine.calculate_all(context)
        
        assert isinstance(result.opportunity_score, float)
        assert MIN_OPPORTUNITY_SCORE <= result.opportunity_score <= MAX_OPPORTUNITY_SCORE
        assert isinstance(result.weighted_score, float)
        assert 0.0 <= result.weighted_score <= 5.0
        assert isinstance(result.dimension_scores, DimensionScores)
        assert isinstance(result.rationale, ScoringRationale)
        assert isinstance(result.missing_information, list)
        assert result.cluster_id == 1
        assert result.product_id == 1
    
    def test_dimension_scores_in_valid_range(self, engine, sample_cluster_summary):
        """Test all dimension scores are in 1-5 range."""
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result = engine.calculate_all(context)
        
        scores = result.dimension_scores
        assert MIN_DIMENSION_SCORE <= scores.frequency <= MAX_DIMENSION_SCORE
        assert MIN_DIMENSION_SCORE <= scores.severity <= MAX_DIMENSION_SCORE
        assert MIN_DIMENSION_SCORE <= scores.segment_impact <= MAX_DIMENSION_SCORE
        assert MIN_DIMENSION_SCORE <= scores.recency <= MAX_DIMENSION_SCORE
        assert MIN_DIMENSION_SCORE <= scores.business_relevance <= MAX_DIMENSION_SCORE
    
    def test_opportunity_score_formula(self, engine, sample_cluster_summary):
        """Test opportunity score = weighted_score * 20."""
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result = engine.calculate_all(context)
        
        expected = round(result.weighted_score * 20, 1)
        assert abs(result.opportunity_score - expected) < 0.1
    
    def test_opportunity_score_clamped(self, engine, sample_cluster_summary):
        """Test opportunity score clamped to 20-100 range."""
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result = engine.calculate_all(context)
        
        assert result.opportunity_score >= MIN_OPPORTUNITY_SCORE
        assert result.opportunity_score <= MAX_OPPORTUNITY_SCORE
    
    def test_frequency_score_buckets(self, engine):
        """Test frequency score follows bucket thresholds."""
        test_cases = [
            (1, 1),   # 1-5: 1
            (5, 1),
            (6, 2),   # 6-15: 2
            (15, 2),
            (16, 3),  # 16-40: 3
            (40, 3),
            (41, 4),  # 41-100: 4
            (100, 4),
            (101, 5), # 100+: 5
            (500, 5),
        ]
        
        for count, expected in test_cases:
            summary = ClusterFeedbackSummary(
                cluster_id=1,
                product_id=1,
                feedback_count=count,
                category_distribution={},
                severity_distribution={},
                sentiment_distribution={},
                segment_distribution={"test": count},
                date_range={"max_date": datetime.utcnow()},
                avg_confidence=0.8,
                source_distribution={},
            )
            context = ScoringContext(cluster_summary=summary)
            result = engine.calculate_all(context)
            assert result.dimension_scores.frequency == expected, \
                f"Count {count}: expected {expected}, got {result.dimension_scores.frequency}"
    
    def test_severity_score_calculation(self, engine):
        """Test severity score from distribution."""
        # All critical should give high score
        summary = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=10,
            category_distribution={},
            severity_distribution={"critical": 10},
            sentiment_distribution={"negative": 10},
            segment_distribution={"test": 10},
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context = ScoringContext(cluster_summary=summary)
        result = engine.calculate_all(context)
        assert result.dimension_scores.severity >= 4
        
        # All low with positive sentiment should give low score
        summary2 = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=10,
            category_distribution={},
            severity_distribution={"low": 10},
            sentiment_distribution={"positive": 10},
            segment_distribution={"test": 10},
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context2 = ScoringContext(cluster_summary=summary2)
        result2 = engine.calculate_all(context2)
        assert result2.dimension_scores.severity <= 2
    
    def test_segment_impact_score(self, engine):
        """Test segment impact based on segment count and concentration."""
        # Many segments
        summary = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=20,
            category_distribution={},
            severity_distribution={},
            sentiment_distribution={},
            segment_distribution={
                "seg1": 4, "seg2": 4, "seg3": 4, "seg4": 4, "seg5": 4
            },
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context = ScoringContext(cluster_summary=summary)
        result = engine.calculate_all(context)
        assert result.dimension_scores.segment_impact >= 4
        
        # Single segment
        summary2 = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=20,
            category_distribution={},
            severity_distribution={},
            sentiment_distribution={},
            segment_distribution={"enterprise": 20},
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context2 = ScoringContext(cluster_summary=summary2)
        result2 = engine.calculate_all(context2)
        assert result2.dimension_scores.segment_impact <= 3
    
    def test_recency_score_buckets(self, engine):
        """Test recency score from date buckets."""
        now = datetime.utcnow()
        
        test_cases = [
            (now - timedelta(days=15), 5),      # 0-30 days
            (now - timedelta(days=60), 4),      # 31-90 days
            (now - timedelta(days=120), 3),     # 91-180 days
            (now - timedelta(days=270), 2),     # 181-365 days
            (now - timedelta(days=400), 1),     # 365+ days
        ]
        
        for date, expected in test_cases:
            summary = ClusterFeedbackSummary(
                cluster_id=1,
                product_id=1,
                feedback_count=10,
                category_distribution={},
                severity_distribution={},
                sentiment_distribution={},
                segment_distribution={"test": 10},
                date_range={"max_date": date},
                avg_confidence=0.8,
                source_distribution={},
            )
            context = ScoringContext(cluster_summary=summary)
            result = engine.calculate_all(context)
            assert result.dimension_scores.recency == expected, \
                f"Date {date}: expected {expected}, got {result.dimension_scores.recency}"
    
    def test_business_relevance_from_categories(self, engine):
        """Test business relevance from category importance."""
        # High importance categories
        summary = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=20,
            category_distribution={
                "reliability_downtime": 15,
                "data_accuracy": 5,
            },
            severity_distribution={},
            sentiment_distribution={},
            segment_distribution={"test": 20},
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context = ScoringContext(cluster_summary=summary)
        result = engine.calculate_all(context)
        assert result.dimension_scores.business_relevance >= 4
        
        # Low importance categories
        summary2 = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=20,
            category_distribution={
                "feature_request": 15,
                "pricing_value": 5,
            },
            severity_distribution={},
            sentiment_distribution={},
            segment_distribution={"test": 20},
            date_range={"max_date": datetime.utcnow()},
            avg_confidence=0.8,
            source_distribution={},
        )
        context2 = ScoringContext(cluster_summary=summary2)
        result2 = engine.calculate_all(context2)
        assert result2.dimension_scores.business_relevance <= 3
    
    def test_missing_information_detection(self, engine):
        """Test missing information is identified."""
        # No segment data, no dates, low confidence, low feedback count
        summary = ClusterFeedbackSummary(
            cluster_id=1,
            product_id=1,
            feedback_count=3,  # < 5 triggers frequency warning
            category_distribution={},
            severity_distribution={},
            sentiment_distribution={},
            segment_distribution={},  # Empty!
            date_range={},  # No dates!
            avg_confidence=0.3,  # Low confidence
            source_distribution={},
        )
        context = ScoringContext(cluster_summary=summary)
        result = engine.calculate_all(context)
        
        missing_dims = [m.dimension for m in result.missing_information]
        assert "segment_impact" in missing_dims
        assert "recency" in missing_dims
        assert "business_relevance" in missing_dims
        assert "frequency" in missing_dims
    
    def test_rationale_generation(self, engine, sample_cluster_summary):
        """Test rationale strings are generated for each dimension."""
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result = engine.calculate_all(context)
        
        rationale = result.rationale
        assert "Frequency score" in rationale.frequency
        assert "Severity distribution" in rationale.severity
        assert "segments affected" in rationale.segment_impact
        assert "Recency" in rationale.recency
        assert "Primary categories" in rationale.business_relevance
    
    def test_custom_weights_change_scores(self, sample_cluster_summary):
        """Test that custom weights produce different scores."""
        engine1 = ScoringEngine(ScoringWeights(
            frequency=1.0, severity=0.0, segment_impact=0.0, recency=0.0, business_relevance=0.0
        ))
        engine2 = ScoringEngine(ScoringWeights(
            frequency=0.0, severity=1.0, segment_impact=0.0, recency=0.0, business_relevance=0.0
        ))
        
        context = ScoringContext(cluster_summary=sample_cluster_summary)
        result1 = engine1.calculate_all(context)
        result2 = engine2.calculate_all(context)
        
        # With frequency=1.0, score should equal frequency * 20
        assert abs(result1.opportunity_score - result1.dimension_scores.frequency * 20) < 0.1
        # With severity=1.0, score should equal severity * 20
        assert abs(result2.opportunity_score - result2.dimension_scores.severity * 20) < 0.1


class TestScoringWeights:
    """Tests for ScoringWeights model validation."""
    
    def test_valid_weights_sum_to_one(self):
        """Valid weights summing to 1.0 should pass."""
        weights = ScoringWeights(
            frequency=0.25,
            severity=0.25,
            segment_impact=0.20,
            recency=0.10,
            business_relevance=0.20,
        )
        assert weights.frequency == 0.25
    
    def test_invalid_weights_sum_rejected(self):
        """Weights not summing to 1.0 should raise ValueError."""
        with pytest.raises(ValueError, match="must sum to 1.0"):
            ScoringWeights(
                frequency=0.5,
                severity=0.5,
                segment_impact=0.2,
                recency=0.1,
                business_relevance=0.2,
            )
    
    def test_weights_out_of_range_rejected(self):
        """Weights outside 0-1 range should raise ValueError."""
        with pytest.raises(ValueError):
            ScoringWeights(
                frequency=1.5,
                severity=0.25,
                segment_impact=0.2,
                recency=0.1,
                business_relevance=0.2,
            )


class TestDimensionScores:
    """Tests for DimensionScores model validation."""
    
    def test_valid_scores(self):
        """Scores in 1-5 range should pass."""
        scores = DimensionScores(
            frequency=3, severity=4, segment_impact=2, recency=5, business_relevance=3
        )
        assert scores.frequency == 3
    
    def test_scores_out_of_range_rejected(self):
        """Scores outside 1-5 should raise ValueError."""
        with pytest.raises(ValueError):
            DimensionScores(
                frequency=6, severity=3, segment_impact=3, recency=3, business_relevance=3
            )
        with pytest.raises(ValueError):
            DimensionScores(
                frequency=0, severity=3, segment_impact=3, recency=3, business_relevance=3
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])