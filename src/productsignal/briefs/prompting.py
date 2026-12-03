"""Prompt construction and deterministic sections for opportunity briefs."""

from typing import Dict, List, Tuple

from .models import BRIEF_SECTIONS, DETERMINISTIC_SECTIONS, BriefContext

PROMPT_VERSION = "brief-v1"
MAX_PROMPT_FEEDBACK = 40
MAX_FEEDBACK_CHARS = 700

LLM_SECTIONS: List[str] = [s for s in BRIEF_SECTIONS if s not in DETERMINISTIC_SECTIONS]

_SECTION_GUIDE = {
    "problem_statement": "The customer problem in 1-3 sentences. Factual: cite every sentence.",
    "customer_impact": "How the problem affects customers' work. Factual: cite every sentence.",
    "evidence_summary": "What the feedback shows, across sources. Factual: cite every sentence.",
    "existing_limitations": "Current product limitations customers mention. Factual: cite every sentence.",
    "potential_opportunities": "Product opportunities that could address the problem (recommendations).",
    "risks_and_assumptions": "Risks, unknowns and assumptions. Label assumptions with [ASSUMPTION].",
    "recommended_investigation": "What to investigate next to reduce uncertainty.",
    "suggested_next_steps": "Concrete next steps for the product team.",
}

SYSTEM_PROMPT = """You are a senior product analyst writing an evidence-backed opportunity brief from customer feedback.

EVIDENCE RULES (strict):
1. Cite feedback inline in exactly this format: [FEEDBACK_ID: <id>: "<verbatim quote>"]
   - <id> is the numeric id shown for the feedback item.
   - <verbatim quote> is copied character-for-character from that feedback (a short phrase is best). Never paraphrase inside a citation.
2. In factual sections EVERY sentence must contain at least one citation, or start with [ASSUMPTION] if it is not directly supported.
3. Never state usage, revenue or churn numbers that are not in the input. Customer feedback is a signal, not proof of usage or revenue. Mark unknowns as unknown.
4. Recommendation sections may be uncited, but any citation you include must follow rule 1.

Respond with a single JSON object and nothing else."""


def _clip(text: str) -> str:
    return text if len(text) <= MAX_FEEDBACK_CHARS else text[:MAX_FEEDBACK_CHARS] + " …"


def build_brief_prompt(context: BriefContext) -> Tuple[str, str]:
    feedback_lines = []
    for item in context.feedback[:MAX_PROMPT_FEEDBACK]:
        meta = ", ".join(
            part for part in (item.source, item.customer_segment, (item.created_at or "")[:10]) if part
        )
        feedback_lines.append(f"- FEEDBACK_ID {item.feedback_id} ({meta}): {_clip(item.text)}")

    section_lines = "\n".join(f'  "{name}": "{_SECTION_GUIDE[name]}"' for name in LLM_SECTIONS)
    opp = context.opportunity
    user_prompt = f"""PRODUCT
- Name: {context.product_name}
- Target customers: {context.target_customers or 'unknown'}
- Primary use case: {context.primary_use_case or 'unknown'}

PROBLEM CLUSTER
- Title: {context.cluster_title}
- Description: {context.cluster_description or 'n/a'}
- Feedback records: {context.summary.feedback_count}
- Severity distribution: {context.summary.severity_distribution}
- Segment distribution: {context.summary.segment_distribution}
- Source distribution: {context.summary.source_distribution}

OPPORTUNITY SCORE (deterministic): {opp.get('opportunity_score', 'n/a')}/100

CUSTOMER FEEDBACK (cite only these):
{chr(10).join(feedback_lines)}

Write the brief as a JSON object with exactly these keys (string values):
{{
{section_lines}
}}"""
    return SYSTEM_PROMPT, user_prompt


def _distribution(dist: Dict[str, int]) -> str:
    total = sum(dist.values())
    if not total:
        return "unknown"
    parts = sorted(dist.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{k}: {v} ({v / total:.0%})" for k, v in parts)


def build_deterministic_sections(context: BriefContext) -> Dict[str, str]:
    """Sections computed from cluster statistics and scores (no LLM)."""
    summary, opp = context.summary, context.opportunity
    date_range = summary.date_range or {}
    if date_range.get("min_date") and date_range.get("max_date"):
        period = f"between {date_range['min_date']:%Y-%m-%d} and {date_range['max_date']:%Y-%m-%d}"
    else:
        period = "over an unknown period"

    def score(name: str) -> str:
        value = opp.get(f"{name}_score")
        return f"{value}/5" if value is not None else "unknown"

    frequency = (
        f"{summary.feedback_count} feedback records {period}. "
        f"Severity: {_distribution(summary.severity_distribution)}. "
        f"Sentiment: {_distribution(summary.sentiment_distribution)}. "
        f"Opportunity score {opp.get('opportunity_score', 0):.1f}/100 "
        f"(frequency {score('frequency')}, severity {score('severity')}, "
        f"segment impact {score('segment_impact')}, recency {score('recency')}, "
        f"business relevance {score('business_relevance')})."
    )
    segments = (
        f"Customer segments: {_distribution(summary.segment_distribution)}. "
        f"Sources: {_distribution(summary.source_distribution)}."
    )
    return {"frequency_and_severity": frequency, "affected_segments": segments}
