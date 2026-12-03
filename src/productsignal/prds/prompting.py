"""Prompt construction and the deterministic product-context section for PRDs."""

from typing import Tuple

from .models import DETERMINISTIC_SECTIONS, PRD_SECTIONS, PRDContext

PROMPT_VERSION = "prd-v1"
MAX_PROMPT_FEEDBACK = 25
MAX_FEEDBACK_CHARS = 500

LLM_SECTIONS = [s for s in PRD_SECTIONS if s not in DETERMINISTIC_SECTIONS]

_SECTION_GUIDE = {
    "problem_statement": "string. The customer problem; EVERY sentence cites feedback or starts with [ASSUMPTION].",
    "user_personas": "array of strings. 2-3 personas grounded in the affected segments.",
    "goals_and_non_goals": "string. 'Goals:' and 'Non-goals:' lines.",
    "user_stories": "array of strings. 'As a <persona>, I want <capability> so that <outcome>.'",
    "functional_requirements": "array of strings. Numbered, testable requirements.",
    "acceptance_criteria": "array of strings. Verifiable criteria tied to the requirements.",
    "success_metrics": "array of strings. Measurable metrics; reuse the approved hypothesis metrics when given.",
    "risks_and_dependencies": "string. Risks and dependencies; label assumptions [ASSUMPTION].",
    "open_questions": "array of strings. Unknowns to resolve, e.g. missing baselines or usage data.",
}

SYSTEM_PROMPT = """You are a senior product manager drafting a product requirements document (PRD) from an approved, evidence-backed opportunity brief.

RULES:
1. Cite customer feedback inline in exactly this format: [FEEDBACK_ID: <id>: "<verbatim quote>"] — the quote copied character-for-character from that feedback. Never paraphrase inside a citation.
2. In problem_statement EVERY sentence must cite feedback or start with [ASSUMPTION].
3. Use only the product context, brief, hypothesis and feedback provided. Do not invent usage, revenue, churn or baseline figures — record them as unknown in open_questions.
4. Requirements and acceptance criteria must be specific and testable. This is a draft for human editing.

Respond with a single JSON object and nothing else."""


def build_product_context_section(product) -> str:
    """Deterministic 'Product context' section from the saved product record."""
    lines = [
        f"**Product:** {product.name}",
        f"**Type:** {product.product_type.replace('_', '-')} → {product.category}",
        f"**Target customers:** {product.target_customers or 'unknown'}",
        f"**Primary use case:** {product.primary_use_case or 'unknown'}",
    ]
    if product.key_features:
        lines.append(f"**Key features:** {', '.join(product.key_features)}")
    if product.description:
        lines.append(f"**Description:** {product.description}")
    return "\n\n".join(lines)


def _hypothesis_block(experiment) -> str:
    if experiment is None:
        return "No approved experiment hypothesis is linked; propose success metrics from the brief."
    results = "; ".join(f"{r.metric} = {r.value}" for r in experiment.actual_results) or "none recorded yet"
    return (
        f"- Hypothesis: {experiment.hypothesis_statement}\n"
        f"- Target segment: {experiment.target_segment}\n"
        f"- Primary metric: {experiment.primary_metric}\n"
        f"- Secondary metrics: {', '.join(experiment.secondary_metrics)}\n"
        f"- Guardrails: {experiment.guardrails}\n"
        f"- Actual results: {results}"
    )


def build_prd_prompt(context: PRDContext) -> Tuple[str, str]:
    brief_lines = "\n".join(f"- {name}: {text}" for name, text in context.brief.sections.items())
    feedback_lines = "\n".join(
        f"- FEEDBACK_ID {f.feedback_id} ({f.customer_segment or 'unknown segment'}): "
        f"{f.text if len(f.text) <= MAX_FEEDBACK_CHARS else f.text[:MAX_FEEDBACK_CHARS] + ' …'}"
        for f in context.feedback[:MAX_PROMPT_FEEDBACK]
    )
    keys = "\n".join(f'  "{name}": {_SECTION_GUIDE[name]}' for name in LLM_SECTIONS)
    user_prompt = f"""SAVED PRODUCT CONTEXT
{build_product_context_section(context.product)}

PROBLEM CLUSTER: {context.cluster_title} (opportunity score {context.opportunity.get('opportunity_score', 'n/a')}/100)

APPROVED OPPORTUNITY BRIEF
{brief_lines}

EXPERIMENT HYPOTHESIS
{_hypothesis_block(context.experiment)}

CUSTOMER FEEDBACK (cite only these)
{feedback_lines}

Return a JSON object with exactly these keys:
{{
{keys}
}}"""
    return SYSTEM_PROMPT, user_prompt
