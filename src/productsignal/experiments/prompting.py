"""Prompt construction for experiment hypothesis generation."""

from typing import Tuple

from productsignal.evidence import format_citation  # re-exported for callers

from .models import COMPONENTS, ExperimentContext

PROMPT_VERSION = "hypothesis-v1"
MAX_PROMPT_FEEDBACK = 30
MAX_FEEDBACK_CHARS = 600

_BRIEF_SECTIONS_IN_PROMPT = (
    "problem_statement",
    "customer_impact",
    "evidence_summary",
    "affected_segments",
    "frequency_and_severity",
    "existing_limitations",
    "potential_opportunities",
    "risks_and_assumptions",
)

SYSTEM_PROMPT = """You are a senior product analyst turning an approved opportunity brief into a testable experiment hypothesis.

EVIDENCE RULES (strict):
1. Cite feedback inline in exactly this format: [FEEDBACK_ID: <id>: "<verbatim quote>"]
   - <id> is the numeric id shown for the feedback item.
   - The quote is copied character-for-character from that feedback (a short phrase is best). Never paraphrase inside a citation.
2. In problem_statement and hypothesis_statement EVERY sentence must cite feedback, or start with [ASSUMPTION] if it is not directly supported.
3. Do not invent usage, revenue, churn or baseline numbers. Unknown values stay unknown.

EXPERIMENT DESIGN:
- target_segment, primary_metric, secondary_metrics, test_approach and guardrails are SUGGESTIONS for the team to validate, not measured results. Make metrics specific and measurable.
- hypothesis_statement follows "If we <change>, then <measurable outcome> for <segment>, because <evidence>."

Respond with a single JSON object and nothing else."""

FEW_SHOT_EXAMPLES = f"""Example output (ids and quotes are illustrative):
{{
  "problem_statement": "New customers struggle to configure automations {format_citation(12, 'Setting up automations is confusing')}.",
  "hypothesis_statement": "If we add guided automation setup, then setup completion will rise for new SMB customers, because they ask for guidance {format_citation(15, 'needs a guided setup')}.",
  "target_segment": "New SMB customers in their first 30 days",
  "primary_metric": "Automation setup completion rate",
  "secondary_metrics": ["Automation-related support tickets", "Time to first working automation"],
  "test_approach": "A/B test: 50% of new accounts receive guided setup for 4 weeks.",
  "guardrails": "Median setup time must not increase by more than 10%."
}}"""


def _clip(text: str) -> str:
    return text if len(text) <= MAX_FEEDBACK_CHARS else text[:MAX_FEEDBACK_CHARS] + " …"


def build_experiment_prompt(context: ExperimentContext) -> Tuple[str, str]:
    brief_lines = "\n".join(
        f"- {name}: {context.brief.sections.get(name, '')}" for name in _BRIEF_SECTIONS_IN_PROMPT
    )
    feedback_lines = "\n".join(
        f"- FEEDBACK_ID {item.feedback_id} ({item.customer_segment or 'unknown segment'}): {_clip(item.text)}"
        for item in context.feedback[:MAX_PROMPT_FEEDBACK]
    )
    opp = context.opportunity
    user_prompt = f"""PRODUCT: {context.product_name} (target customers: {context.target_customers or 'unknown'})
PROBLEM CLUSTER: {context.cluster_title}
Opportunity score (deterministic): {opp.get('opportunity_score', 'n/a')}/100 — frequency {opp.get('frequency_score')}/5, severity {opp.get('severity_score')}/5, segment impact {opp.get('segment_impact_score')}/5

APPROVED OPPORTUNITY BRIEF:
{brief_lines}

CUSTOMER FEEDBACK (cite only these):
{feedback_lines}

{FEW_SHOT_EXAMPLES}

Return a JSON object with exactly these keys: {', '.join(COMPONENTS)}.
secondary_metrics is a JSON array of strings; every other value is a string."""
    return SYSTEM_PROMPT, user_prompt
