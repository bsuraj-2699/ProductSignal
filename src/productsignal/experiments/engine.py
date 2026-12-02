"""
Experiment Hypothesis Generation Engine.

Orchestrates LLM calls, validation, and evidence traceability.
"""

import json
import re
import time
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple

from productsignal.config import ProductVibe, ProviderConfig, load_vibe_config
from productsignal.llm import create_provider, LLMProvider
from productsignal.llm.base import LLMResponseError, LLMTimeoutError, LLMConnectionError
from .models import (
    Experiment,
    ExperimentGenerationRequest,
    ExperimentComponent,
    EvidenceReference,
    ValidationResult,
)
from .prompting import build_experiment_prompt
from .validation import ValidationPipeline
from .repository import ExperimentRepository
from .models import (
    Experiment,
    ExperimentGenerationRequest,
    ValidationResult,
    ExperimentError,
    OpportunityNotFoundError,
    OpportunityBriefNotFoundError,
    NoClassifiedFeedbackError,
    ValidationError,
    LLMProviderError,
    DatabaseError,
)
from .repository import ExperimentRepository
from productsignal.classification.repository import ClassificationRepository
from productsignal.clustering.repository import SqliteClusterRepository as ClusterRepository


class ExperimentEngine:
    """
    Core engine for generating experiment hypotheses from opportunity briefs.
    
    Orchestrates LLM calls, validation, and evidence traceability.
    """
    
    # Required hypothesis components (from saas.yaml experiment_hypothesis_template)
    REQUIRED_COMPONENTS = [
        "problem_statement",
        "hypothesis_statement", 
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails",
    ]
    
    def __init__(
        self,
        provider: Optional = None,
        validation_pipeline: Optional = None,
        repository: Optional = None,
    ):
        """
        Initialize the experiment engine.
        
        Args:
            provider: LLM provider instance (created from vibe config if not provided)
            validation_pipeline: Validation pipeline instance
            repository: Repository for database operations
        """
        self.provider = provider
        self.validation_pipeline = validation_pipeline or ValidationPipeline()
        self.repository = repository or ExperimentRepository()
        
    def _get_provider(self, vibe: 'ProductVibe') -> 'LLMProvider':
        """Get or create LLM provider from vibe config."""
        if self.provider is not None:
            return self.provider
        # Create provider from vibe config
        provider_config = ProviderConfig(
            name=vibe.provider.name,
            model=vibe.provider.model,
            base_url=vibe.provider.base_url,
            timeout_seconds=vibe.provider.timeout_seconds,
            temperature=vibe.provider.temperature,
            api_key=vibe.provider.api_key,
        )
        return create_provider(config=provider_config)
    
    def generate(self, request: ExperimentGenerationRequest) -> 'Experiment':
        """
        Generate an experiment hypothesis from an approved opportunity brief.
        
        Args:
            request: Generation request with opportunity IDs and parameters
            
        Returns:
            Validated Experiment with all 7 components and evidence references
            
        Raises:
            OpportunityNotFoundError: Opportunity not found
            OpportunityBriefNotFoundError: Brief not found or not approved
            NoClassifiedFeedbackError: No classified feedback in cluster
            LLMProviderError: LLM call failed
            ValidationError: LLM output failed validation
        """
        # Load opportunity and brief
        from productsignal.scoring.repository import OpportunityRepository
        from productsignal.classification.repository import ClassificationRepository
        
        opp_repo = OpportunityRepository()
        brief_repo = ClassificationRepository()  # Reuse for briefs
        cluster_repo = ClassificationRepository()
        
        # Load opportunity
        opportunity = opp_repo.get_opportunity(request.opportunity_id)
        if not opportunity:
            raise OpportunityNotFoundError(f"Opportunity {request.opportunity_id} not found")
        
        # Load opportunity brief
        brief = self.repository.get_opportunity_brief(request.opportunity_brief_id)
        if not brief or brief.status != 'approved':
            raise OpportunityBriefNotFoundError(
                f"Approved opportunity brief {request.opportunity_brief_id} not found"
            )
        
        # Load cluster feedback
        cluster_summary = self._load_cluster_summary(opportunity.cluster_id)
        if not cluster_summary or cluster_summary.feedback_count == 0:
            raise NoClassifiedFeedbackError(
                f"No classified feedback in cluster {opportunity.cluster_id}"
            )
        
        # Load opportunity scores
        opportunity_scores = self._load_opportunity_scores(request.opportunity_id)
        
        # Build prompt
        from productsignal.config import ProductVibe, load_vibe_config
        vibe = load_vibe_config("saas")
        
        # Build prompt
        system_prompt, user_prompt = build_experiment_prompt(
            vibe=vibe,
            opportunity_brief=self._load_brief(request.opportunity_brief_id),
            cluster_summary=self._load_cluster_summary(opportunity.cluster_id),
            opportunity_scores=self._load_opportunity_scores(request.opportunity_id),
            generation_request=ExperimentGenerationRequest(
                opportunity_id=request.opportunity_id,
                opportunity_brief_id=request.opportunity_brief_id,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                include_evidence=request.include_evidence,
            )
        )
        
        # Load vibe for provider creation
        vibe = self._load_vibe()
        
        # Get provider
        provider = self._get_provider(vibe)
        
        # Generate with retry logic
        response = self._generate_with_retry(
            provider=provider,
            system_prompt=self._build_system_prompt(),
            user_prompt=self._build_user_prompt(
                brief=self._load_brief(request.opportunity_brief_id),
                cluster_summary=self._load_cluster_summary(opportunity.cluster_id),
                opportunity_scores=self._load_opportunity_scores(request.opportunity_id),
            ),
            temperature=request.temperature,
            timeout=request.max_tokens / 1000 * 30,  # Rough timeout estimate
        )
        
        # Parse response
        experiment = self._parse_response(response, request)
        
        # Validate
        validation_result = self.validation_pipeline.validate(experiment)
        if not validation_result.is_valid:
            raise ValidationError(f"Validation failed: {validation_result.unsupported_claims}")
        
        return experiment
    
    def _build_system_prompt(self) -> str:
        """Build the system prompt for hypothesis generation."""
        return """You are an expert product analyst generating structured experiment hypotheses from customer feedback evidence.

Your task is to generate a structured experiment hypothesis with exactly 7 components:
1. problem_statement - Clear articulation of the customer problem
2. hypothesis_statement - Testable hypothesis statement  
3. target_segment - Target customer segment for experiment
4. primary_metric - Primary success metric (measurable)
5. secondary_metrics - Secondary success metrics (comma-separated)
6. test_approach - Test methodology (A/B test, controlled rollout, etc.)
7. guardrails - Guardrail metrics and thresholds

CRITICAL RULES:
1. Every factual claim MUST include inline citations in format: [FEEDBACK_ID: "verbatim quote"]
2. Assumptions must be explicitly labeled with [ASSUMPTION] prefix
3. All metrics must be specific and measurable
4. Evidence must be verbatim quotes from source feedback
6. Output MUST be valid JSON matching the specified schema
7. Temperature: 0.1 for consistency

EVIDENCE GUARDRAILS:
- Every factual claim MUST have at least one evidence reference
- Zero tolerance for unsupported claims (max_claims_without_evidence: 0)
- Facts must have evidence references, assumptions must be labeled
- Output MUST be valid JSON matching the specified schema

Output format: JSON object with keys: problem_statement, hypothesis_statement, target_segment, primary_metric, secondary_metrics, test_approach, guardrails"""

    def _build_user_prompt(
        self,
        brief: 'OpportunityBrief',
        cluster_summary: 'ClusterFeedbackSummary',
        opportunity_scores: dict,
    ) -> str:
        """Build user prompt with opportunity brief and cluster evidence."""
        # Build evidence text
        evidence_lines = []
        for quote in brief.evidence_quotes[:10]:
            evidence_lines.append(f"- {quote[:200]}...")
        
        evidence_text = "\n".join(evidence_lines) if evidence_lines else "No evidence quotes available."
        
        return f"""Generate an experiment hypothesis from the following approved opportunity brief and cluster evidence.

OPPORTUNITY BRIEF:
- Problem Statement: {brief.problem_statement}
- Customer Impact: {brief.customer_impact}
- Evidence Summary: {brief.evidence_summary}
- Affected Segments: {brief.affected_segments}
- Frequency & Severity: {brief.frequency_and_severity}
- Existing Limitations: {brief.existing_limitations}
- Potential Opportunities: {brief.potential_opportunities}
- Risks and Assumptions: {brief.risks_and_assumptions}
- Recommended Investigation: {brief.recommended_investigation}
- Suggested Next Steps: {brief.suggested_next_steps}

CLUSTER EVIDENCE:
- Feedback Count: {cluster_summary.feedback_count}
- Categories: {cluster_summary.category_distribution}
- Severity Distribution: {cluster_summary.severity_distribution}
- Sentiment Distribution: {cluster_summary.sentiment_distribution}
- Segments: {cluster_summary.segment_distribution}
- Date Range: {cluster_summary.date_range.get('min_date', 'N/A')} to {cluster_summary.date_range.get('max_date', 'N/A')}
- Avg Confidence: {cluster_summary.avg_confidence:.2f}
- Source Distribution: {cluster_summary.source_distribution}

EVIDENCE QUOTES:
{chr(10).join([f'- {q[:200]}...' for q in brief.evidence_quotes[:10]])}

OPPORTUNITY SCORES:
- Frequency Score: {opportunity_scores.get('frequency', 'N/A')}/5
- Severity Score: {opportunity_scores.get('severity', 'N/A')}/5
- Segment Impact Score: {opportunity_scores.get('segment_impact', 'N/A')}/5
- Recency Score: {opportunity_scores.get('recency', 'N/A')}/5
- Business Relevance Score: {opportunity_scores.get('business_relevance', 'N/A')}/5
- Overall Opportunity Score: {opportunity_scores.get('opportunity_score', 'N/A')}/100

REQUIRED COMPONENTS (must include all 7):
1. problem_statement
2. hypothesis_statement
3. target_segment
4. primary_metric
5. secondary_metrics
6. test_approach
7. guardrails

REQUIRED OUTPUT FORMAT: JSON object with keys: problem_statement, hypothesis_statement, target_segment, primary_metric, secondary_metrics, test_approach, guardrails

INCLUDE EVIDENCE REFERENCES in format: [FEEDBACK_ID: "verbatim quote"]

Generate the experiment hypothesis now."""

    def _load_vibe(self):
        """Load the active vibe configuration."""
        from productsignal.config import load_vibe_config
        return load_vibe_config("saas")
    
    def _load_brief(self, brief_id: int):
        """Load opportunity brief by ID."""
        from productsignal.classification.repository import ClassificationRepository
        repo = ClassificationRepository()
        brief = repo.get_opportunity_brief(brief_id)
        if not brief:
            raise OpportunityBriefNotFoundError(f"Brief {brief_id} not found")
        return brief
    
    def _load_cluster_summary(self, cluster_id: int):
        """Load cluster feedback summary."""
        from productsignal.clustering.repository import SqliteClusterRepository as ClusterRepository
        repo = ClusterRepository()
        return repo.get_cluster_feedback_summary(cluster_id)
    
    def _load_opportunity_scores(self, opportunity_id: int) -> dict:
        """Load opportunity scores from scoring service."""
        from productsignal.scoring.repository import OpportunityRepository
        repo = OpportunityRepository()
        opportunity = repo.get_opportunity(opportunity_id)
        if opportunity:
            return {
                'frequency': opportunity.frequency_score,
                'severity': opportunity.severity_score,
                'segment_impact': opportunity.segment_impact_score,
                'recency': opportunity.recency_score,
                'business_relevance': opportunity.business_relevance_score,
                'opportunity_score': opportunity.opportunity_score,
            }
        return {}
    
    def _generate_with_retry(
        self,
        provider,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        timeout: float,
    ) -> str:
        """
        Generate with retry logic for rate limits.
        
        Args:
            provider: LLM provider instance
            system_prompt: System prompt
            user_prompt: User prompt
            temperature: Generation temperature
            timeout: Request timeout in seconds
            
        Returns:
            Raw LLM response text
        """
        max_retries = 3
        base_delay = 1.0
        
        for attempt in range(3 + 1):
            try:
                response = provider.generate(
                    prompt=user_prompt,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    timeout=timeout,
                )
                return response.text
            except Exception as e:
                # Check if it's a rate limit error (429)
                if "429" in str(e) or "rate limit" in str(e).lower():
                    if attempt < 3:
                        delay = base_delay * (2 ** attempt)
                        time.sleep(delay)
                        continue
                # For other errors or max retries exceeded, re-raise
                raise LLMProviderError(f"LLM generation failed: {e}") from e
        
        raise LLMProviderError("Max retries exceeded for LLM generation")
    
    def _parse_response(self, response_text: str, request) -> 'Experiment':
        """
        Parse LLM JSON response into Experiment model.
        
        Args:
            response_text: Raw LLM response text
            request: Generation request
            
        Returns:
            Parsed Experiment model
        """
        try:
            data = json.loads(response_text)
        except json.JSONDecodeError as e:
            raise ValidationError(f"Failed to parse LLM response as JSON: {e}")
        
        # Validate required components
        missing = [c for c in self.REQUIRED_COMPONENTS if c not in data]
        if missing:
            raise ValidationError(f"Missing required components: {missing}")
        
        # Extract evidence references from content
        evidence_refs = self._extract_evidence_references(data)
        
        return Experiment(
            opportunity_id=1,  # Will be set by service
            opportunity_brief_id=1,
            product_id=1,
            status="draft",
            problem_statement=data.get("problem_statement", ""),
            hypothesis_statement=data.get("hypothesis_statement", ""),
            target_segment=data.get("target_segment", ""),
            primary_metric=data.get("primary_metric", ""),
            secondary_metrics=data.get("secondary_metrics", []),
            test_approach=data.get("test_approach", ""),
            guardrails=data.get("guardrails", ""),
            evidence_references=evidence_refs,
            generated_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
    
    def _extract_evidence_references(self, data: dict) -> List[Dict[str, Any]]:
        """Extract evidence references from component content."""
        evidence_refs = []
        citation_pattern = re.compile(r'\[FEEDBACK_ID:\s*(\d+):\s*"([^"]+)"\]')
        
        for component_name, content in data.items():
            if isinstance(content, str):
                matches = citation_pattern.findall(content)
                for feedback_id_str, quote in matches:
                    try:
                        feedback_id = int(feedback_id_str)
                        evidence_refs.append({
                            "feedback_id": feedback_id,
                            "quote": quote,
                            "supports": component_name,
                            "relevance_score": 1.0,
                        })
                    except ValueError:
                        continue
        
        return evidence_refs


# Backwards compatibility alias
ExperimentEngine = ExperimentEngine