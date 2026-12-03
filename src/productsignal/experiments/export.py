"""
Markdown export for experiment hypotheses (FR-021, Markdown only for now).

Suggested experiment design and actual measured results are rendered in
separate, explicitly labelled sections (FR-024).
"""

from typing import Any, Dict, List, Optional

from .models import COMPONENT_TITLES, SUGGESTED_COMPONENTS, Experiment


def _section_text(experiment: Experiment, name: str) -> str:
    if name == "secondary_metrics":
        return "\n".join(f"- {m}" for m in experiment.secondary_metrics) or "_none_"
    return getattr(experiment, name) or "_empty_"


def to_markdown(
    experiment: Experiment,
    evidence: Optional[List[Dict[str, Any]]] = None,
    include_history: bool = False,
) -> str:
    lines = [
        f"# Experiment Hypothesis #{experiment.experiment_id}",
        "",
        f"- **Status:** {experiment.status}",
        f"- **Opportunity brief:** #{experiment.opportunity_brief_id} (opportunity #{experiment.opportunity_id})",
    ]
    meta = experiment.generation_metadata
    if meta:
        lines.append(f"- **Generated with:** {meta.get('provider', '?')} / {meta.get('model', '?')} ({meta.get('prompt_version', '')})")
    lines.append("")

    for name in ("problem_statement", "hypothesis_statement"):
        lines += [f"## {COMPONENT_TITLES[name]}", "", _section_text(experiment, name), ""]

    lines += ["## Suggested experiment", "", "_AI-suggested design — not measured results._", ""]
    for name in ("target_segment", "primary_metric", "secondary_metrics", "test_approach", "guardrails"):
        assert name in SUGGESTED_COMPONENTS
        lines += [f"### {COMPONENT_TITLES[name]} (suggested)", "", _section_text(experiment, name), ""]

    lines += ["## Actual results", ""]
    if experiment.actual_results:
        lines += ["| Metric | Actual value | Recorded | By | Notes |", "|---|---|---|---|---|"]
        for r in experiment.actual_results:
            lines.append(f"| {r.metric} | {r.value} | {r.recorded_at[:10]} | {r.recorded_by} | {r.notes or ''} |")
    else:
        lines.append("_No actual results recorded yet._")
    lines.append("")

    if evidence:
        lines += ["## Evidence", ""]
        for ref in evidence:
            source = ", ".join(str(p) for p in (ref.get("source"), ref.get("customer_segment"), (ref.get("created_at") or "")[:10]) if p)
            lines.append(f"- **Feedback {ref['feedback_id']}** ({source}) supports _{ref['supports']}_: \"{ref['quote']}\"")
        lines.append("")

    if include_history and experiment.version_history:
        lines += ["## Version history", ""]
        for snap in experiment.version_history:
            lines.append(f"- {snap['timestamp']} — {snap['user']}: {', '.join(snap['changes'])}")
        lines.append("")

    return "\n".join(lines)
