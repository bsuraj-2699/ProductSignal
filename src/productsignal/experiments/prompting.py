"""
Prompt construction for Experiment Hypothesis Generation.

Builds structured prompts for LLM-based hypothesis generation using
the active Product Vibe's experiment hypothesis template and cluster evidence.
"""

from typing import List, Tuple, Optional
from productsignal.config import ProductVibe, ProviderConfig
from productsignal.scoring.models import ClusterFeedbackSummary


# Few-shot examples for consistent formatting
FEW_SHOT_EXAMPLES = """
Example 1:
Input:
Opportunity Brief:
- Problem Statement: Customers struggle with slow dashboard loading times
- Customer Impact: Users abandon workflows due to 10+ second load times
- Evidence Summary: 45 feedback items report slow performance, 67% mention dashboard specifically
- Frequency & Severity: 45 occurrences, severity HIGH
- Existing Limitations: Current caching only applies to API responses, not frontend rendering

Output:
{
  "problem_statement": "Customers experience unacceptably slow dashboard loading times, with median load times exceeding 10 seconds, causing workflow abandonment and frustration [FEEDBACK_ID: 123, FEEDBACK_ID: 456].",
  "hypothesis_statement": "If we implement client-side caching with incremental data loading, dashboard load times will decrease by at least 60%, reducing workflow abandonment by 40% [FEEDBACK_ID: 123].",
  "target_segment": "Enterprise customers using dashboard analytics daily",
  "primary_metric": "Dashboard load time (seconds)",
  "secondary_metrics": ["Time to first meaningful paint", "API response time", "User session duration"],
  "test_approach": "A/B test with 50% of enterprise users receiving incremental loading, 50% control group. Run for 4 weeks.",
  "guardrails": "Guardrail: Page error rate must not increase >1%. Guardrail: Mobile load time must not increase >10%."
}

Example 2:
Input:
Opportunity Brief:
- Problem Statement: Users cannot easily configure automation workflows
- Customer Impact: 78% of new users abandon automation setup within 10 minutes
- Evidence Summary: 32 feedback items mention confusing setup, 15 mention missing guidance
- Frequency & Severity: 32 occurrences, severity MEDIUM
- Existing Limitations: No guided setup, documentation is outdated

Output:
{
  "problem_statement": "New users struggle to configure automation workflows due to complex setup process and lack of guided onboarding [FEEDBACK_ID: 789, FEEDBACK_ID: 101].",
  "hypothesis_statement": "If we introduce a guided setup wizard with contextual help, automation setup completion rate will increase by 50% within 30 days [FEEDBACK_ID: 789].",
  "target_segment": "New SaaS customers (0-30 days)",
  "primary_metric": "Automation setup completion rate (%)",
  "secondary_metrics": ["Time to first successful automation", "Support ticket volume", "User satisfaction score"],
  "test_approach": "Controlled rollout to 20% of new users with guided wizard vs control group. Measure completion rates over 30 days.",
  "guardrails": "Guardrail: Setup time must not increase >20%. Guardrail: Error rate must not increase >5%."
}
"""


def format_citation(feedback_id: int, quote: str) -> str:
    """
    Format an inline citation for evidence references.
    
    Args:
        feedback_id: The feedback record ID
        quote: Verbatim quote from the feedback text
        
    Returns:
        Formatted citation string: [FEEDBACK_ID: "verbatim quote"]
    """
    # Escape quotes in the quote
    escaped_quote = quote.replace('"', '\\"')
    return f'[FEEDBACK_ID: {feedback_id}: "{quote}"]'


def build_experiment_prompt(
    vibe: 'ProductVibe',
    opportunity_brief: 'OpportunityBrief',
    cluster_summary: 'ClusterFeedbackSummary',
    opportunity_scores: dict,
    generation_request: 'ExperimentGenerationRequest'
) -> tuple[str, str]:
    """
    Build the system prompt and user prompt for experiment hypothesis generation.
    
    Args:
        vibe: Active Product Vibe with experiment hypothesis template
        opportunity_brief: Approved opportunity brief with evidence
        cluster_summary: Aggregated feedback statistics for the cluster
        opportunity_scores: Scoring breakdown (frequency, severity, etc.)
        generation_request: Generation parameters
        
    Returns:
        Tuple of (system_prompt, user_prompt)
    """
    # Build system prompt with instructions
    system_prompt = """You are an expert product analyst generating structured experiment hypotheses from customer feedback evidence.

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
3. Evidence must be verbatim quotes from source feedback
4. Output MUST be valid JSON matching the specified schema
5. Temperature: 0.1 for consistency

EVIDENCE GUARDRAILS:
- Every factual claim MUST have at least one evidence reference
- Zero tolerance for unsupported claims (max_claims_without_evidence = 0)
- Facts must have evidence references, assumptions must be labeled
- Preserve original feedback verbatim in citations

Output format: JSON object with keys: problem_statement, hypothesis_statement, target_segment, primary_metric, secondary_metrics, test_approach, guardrails"""

    # Build evidence summary from cluster
    evidence_lines = []
    if cluster_summary.evidence_quotes:
        for i, quote in enumerate(cluster_summary.evidence_quotes[:10]):
            evidence_lines.append(f"- {quote[:200]}...")
    
    evidence_text = "\n".join(evidence_lines) if evidence_lines else "No evidence quotes available."
    
    # Build user prompt with all context
    user_prompt = f"""Generate an experiment hypothesis from the following approved opportunity brief and cluster evidence.

OPPORTUNITY BRIEF:
- Problem Statement: {opportunity_brief.problem_statement}
- Customer Impact: {opportunity_brief.customer_impact}
- Evidence Summary: {opportunity_brief.evidence_summary}
- Affected Segments: {opportunity_brief.affected_segments}
- Frequency & Severity: {opportunity_brief.frequency_and_severity}
- Existing Limitations: {opportunity_brief.existing_limitations}
- Potential Opportunities: {opportunity_brief.potential_opportunities}
- Risks and Assumptions: {opportunity_brief.risks_and_assumptions}
- Recommended Investigation: {opportunity_brief.recommended_investigation}
- Suggested Next Steps: {opportunity_brief.suggested_next_steps}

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
{evidence_text}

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
5. test_approach
6. guardrails

REQUIRED OUTPUT FORMAT: JSON object with keys: problem_statement, hypothesis_statement, target_segment, primary_metric, secondary_metrics, test_approach, guardrails

{"" if not generation_request.include_evidence else "INCLUDE EVIDENCE REFERENCES in format: [FEEDBACK_ID: \"verbatim quote\"]"}

Generate the experiment hypothesis now."""

    return system_prompt, user_prompt


# Few-shot examples for consistent formatting
FEW_SHOT_EXAMPLES = """
Example 1:
Input:
Opportunity Brief:
- Problem Statement: Customers struggle with slow dashboard loading times
- Customer Impact: Users abandon workflows due to 10+ second load times
- Evidence Summary: 45 feedback items report slow performance, 67% mention dashboard specifically
- Frequency & Severity: 45 occurrences, severity HIGH
- Existing Limitations: Current caching only applies to API responses, not frontend rendering

Output:
{{
  "problem_statement": "Customers experience unacceptably slow dashboard loading times, with median load times exceeding 10 seconds, causing workflow abandonment and frustration [FEEDBACK_ID: 123, FEEDBACK_ID: 456].",
  "hypothesis_statement": "If we implement client-side caching with incremental data loading, dashboard load times will decrease by at least 60%, reducing workflow abandonment by 40% [FEEDBACK_ID: 123].",
  "target_segment": "Enterprise customers using dashboard analytics daily",
  "primary_metric": "Dashboard load time (seconds)",
  "secondary_metrics": ["Time to first meaningful paint", "API response time", "User session duration"],
  "test_approach": "A/B test with 50% of enterprise users receiving incremental loading, 50% control group. Run for 4 weeks.",
  "guardrails": "Guardrail: Page error rate must not increase >1%. Guardrail: Mobile load time must not increase >10%."
}}

Example 2:
Input:
Opportunity Brief:
- Problem Statement: Users cannot easily configure automation workflows
- Customer Impact: 78% of new users abandon automation setup within 10 minutes
- Evidence Summary: 32 feedback items mention confusing setup, 15 mention missing guidance
- Frequency & Severity: 32 occurrences, severity MEDIUM
- Existing Limitations: No guided setup, documentation is outdated

Output:
{{
  "problem_statement": "New users struggle to configure automation workflows due to complex setup process and lack of guided onboarding [FEEDBACK_ID: 789, FEEDBACK_ID: 101].",
  "hypothesis_statement": "If we introduce a guided setup wizard with contextual help, automation setup completion rate will increase by 50% within 30 days [FEEDBACK_ID: 789].",
  "target_segment": "New SaaS customers (0-30 days)",
  "primary_metric": "Automation setup completion rate (%)",
  "secondary_metrics": ["Time to first successful automation", "Support ticket volume", "User satisfaction score"],
  "test_approach": "Controlled rollout to 20% of new users with guided wizard vs control group. Measure completion rates over 30 days.",
  "guardrails": "Guardrail: Setup time must not increase >20%. Guardrail: Error rate must not increase >5%."
}}
"""