"""Markdown export for draft PRDs (PRD V2 core journey step 17)."""

from typing import Any, Dict, List, Optional

from productsignal.evidence.citations import CITATION_PATTERN

from .models import PRD, PRD_SECTIONS, SECTION_TITLES


def _readable(text: str) -> str:
    """Turn inline citations into a compact, human-readable form."""
    return CITATION_PATTERN.sub(lambda m: f'(FB {m.group(1)}: “{m.group(2).strip()}”)', text)


def to_markdown(prd: PRD, evidence: Optional[List[Dict[str, Any]]] = None, title: Optional[str] = None) -> str:
    lines = [
        f"# PRD: {title or f'Draft #{prd.prd_id}'}",
        "",
        f"_Status: {prd.status} · Source: opportunity brief #{prd.opportunity_brief_id}"
        + (f", experiment hypothesis #{prd.experiment_id}" if prd.experiment_id else "")
        + "_",
        "",
    ]
    for name in PRD_SECTIONS:
        lines += [f"## {SECTION_TITLES[name]}", "", _readable(prd.sections.get(name, "")) or "_empty_", ""]
    if evidence:
        lines += ["## Evidence", ""]
        for ref in evidence:
            meta = ", ".join(str(p) for p in (ref.get("source"), ref.get("customer_segment"), (ref.get("created_at") or "")[:10]) if p)
            lines.append(f"- **FB {ref['feedback_id']}** ({meta}) — {ref['supports']}: “{ref['quote']}”")
        lines.append("")
    return "\n".join(lines)
