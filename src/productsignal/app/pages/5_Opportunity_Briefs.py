"""
Opportunity Briefs page (PRD Feature 5 views + Feature 6; core journey steps 12-15).

Ranked opportunities with their deterministic score breakdown, then an
evidence-backed brief for the selected opportunity: generate, review, edit,
approve. Approved briefs feed the Experiment Hypothesis page.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from productsignal.app import review_ui as ui
from productsignal.briefs import (
    BRIEF_SECTIONS,
    DETERMINISTIC_SECTIONS,
    EVIDENCE_REQUIRED_SECTIONS,
    SECTION_TITLES,
    BriefError,
    BriefService,
    list_opportunity_workspace,
)
from productsignal.config import load_vibe_config
from productsignal.evidence import EDITABLE_STATUSES, InvalidTransitionError
from productsignal.scoring.service import ScoringService

st.set_page_config(page_title="Opportunity Briefs - ProductSignal", page_icon="📋", layout="wide")

DIMENSIONS = [
    ("frequency", "Frequency"),
    ("severity", "Severity"),
    ("segment_impact", "Segment impact"),
    ("recency", "Recency"),
    ("business_relevance", "Business relevance"),
]


def render_scoring_controls(product_id: int, has_opportunities: bool) -> None:
    col1, col2 = st.columns([3, 1])
    with col1:
        if not has_opportunities:
            st.info(
                "No scored opportunities yet. Scoring ranks every active problem cluster "
                "with the deterministic SaaS formula (no LLM)."
            )
    with col2:
        label = "🔄 Re-score clusters" if has_opportunities else "📈 Score opportunities"
        if st.button(label, use_container_width=True, type="secondary" if has_opportunities else "primary"):
            with st.spinner("Scoring clusters…"):
                result = ScoringService().score_all_clusters(product_id, force_rescore=has_opportunities)
            if result.errors:
                st.error("Some clusters could not be scored: " + "; ".join(result.errors[:5]))
            elif not result.opportunity_ids:
                st.warning("No clusters with feedback to score. Run Problem Clustering first.")
                ui.page_link("pages/4_Problem_Clustering.py", label="Go to Problem Clustering", icon="🔍")
            else:
                ui.flash(f"Scored {len(result.opportunity_ids)} opportunities.")
                st.rerun()


def render_rankings(opportunities: list) -> int:
    table = pd.DataFrame([
        {
            "Rank": i + 1,
            "Problem": o["problem_title"],
            "Score": round(o["opportunity_score"] or 0, 1),
            "Feedback": o["feedback_count"],
            **{label: o.get(f"{key}_score") for key, label in DIMENSIONS},
            "Brief": o["latest_brief_status"] or "—",
        }
        for i, o in enumerate(opportunities)
    ])
    st.dataframe(table, hide_index=True, use_container_width=True)

    ids = [o["opportunity_id"] for o in opportunities]
    titles = {o["opportunity_id"]: f"#{i + 1} · {o['problem_title']} ({o['opportunity_score']:.1f})" for i, o in enumerate(opportunities)}
    current = st.session_state.get("brief_page_opportunity")
    index = ids.index(current) if current in ids else 0
    selected = st.selectbox("Select an opportunity", ids, index=index, format_func=titles.get)
    st.session_state["brief_page_opportunity"] = selected
    return selected


def render_score_breakdown(opp: dict) -> None:
    st.subheader("📊 Score breakdown")
    st.caption("Opportunity score = Σ(dimension score × weight) × 20 — deterministic, no LLM involved.")
    cols = st.columns(len(DIMENSIONS) + 1)
    cols[0].metric("Opportunity score", f"{opp['opportunity_score']:.1f}/100")
    for col, (key, label) in zip(cols[1:], DIMENSIONS):
        col.metric(label, f"{opp.get(f'{key}_score', '–')}/5")
    rationale = opp.get("scoring_rationale") or {}
    missing = opp.get("missing_information") or []
    with st.expander("Why these scores?"):
        for key, label in DIMENSIONS:
            if rationale.get(key):
                st.markdown(f"- **{label}:** {rationale[key]}")
    if missing:
        with st.expander(f"⚠️ Missing information ({len(missing)})"):
            for item in missing:
                st.markdown(f"- **{item.get('dimension')}** ({item.get('impact')} impact): {item.get('detail')}")


def render_generate(service: BriefService, opportunity_id: int, vibe, label: str) -> None:
    if st.button(label, type="primary", key=f"generate_brief_{opportunity_id}"):
        try:
            provider = ui.get_provider(vibe)
        except Exception as exc:
            st.error(f"❌ Cannot create LLM provider ({vibe.provider.name}): {exc}")
            st.info(f"Check that {vibe.provider.api_key_env} is set in your .env file.")
            return
        with st.spinner(f"Generating brief with {vibe.provider.name}…"):
            try:
                brief = service.generate(opportunity_id, provider, user=ui.DEFAULT_USER)
            except BriefError as exc:
                st.error(f"❌ Brief generation failed: {exc}")
                st.caption("Nothing was saved. You can retry.")
                return
        st.session_state["brief_page_brief"] = brief.brief_id
        ui.flash("Brief generated as a draft. Review the evidence before approving.")
        st.rerun()


def render_section(service: BriefService, brief, name: str) -> None:
    if name in DETERMINISTIC_SECTIONS:
        tag = ":violet-badge[Computed from cluster data]"
    elif name in EVIDENCE_REQUIRED_SECTIONS:
        tag = ":blue-badge[Fact — citations required]"
    else:
        tag = ":gray-badge[Recommendation]"
    ui.render_editable_section(
        edit_key=f"brief_edit_{brief.brief_id}_{name}",
        title=SECTION_TITLES[name],
        tag=tag,
        text=brief.sections[name],
        editable=brief.status in EDITABLE_STATUSES,
        on_save=lambda text: service.update_section(brief.brief_id, name, text, ui.DEFAULT_USER),
    )


def render_brief(service: BriefService, brief) -> None:
    validation = service.validate(brief)
    header, actions = st.columns([2, 3])
    with header:
        st.markdown(f"### Brief #{brief.brief_id} {ui.STATUS_BADGES[brief.status]}")
        meta = brief.generation_metadata
        if meta:
            st.caption(f"Generated with {meta.get('provider')} / {meta.get('model')} · {meta.get('prompt_version')}")
    with actions:
        def _transition(target: str) -> None:
            try:
                service.transition(brief.brief_id, target, ui.DEFAULT_USER)
            except (BriefError, InvalidTransitionError) as exc:
                st.error(str(exc))
                return
            ui.flash(f"Brief moved to {target}.")
            st.rerun()

        ui.render_transition_buttons(
            brief.status,
            key_prefix=f"brief_{brief.brief_id}",
            on_transition=_transition,
            approve_blocked_reason=None if validation.is_valid else "Fix the evidence issues before approving.",
        )

    ui.render_validation_panel(validation, "the brief cannot be approved until they are fixed.")

    if brief.status == "approved":
        ui.page_link("pages/6_Experiment_Hypothesis.py", label="Next: generate an experiment hypothesis", icon="🧪")

    main, side = st.columns([3, 2])
    with main:
        for name in BRIEF_SECTIONS:
            render_section(service, brief, name)
    with side:
        ui.render_evidence_panel(service.evidence_details(brief))
        ui.render_version_history(brief.version_history)


def main() -> None:
    ui.ensure_database()
    ui.render_sidebar()

    st.title("📋 Opportunities & Briefs")
    st.markdown(
        "Rank problem clusters, inspect why each scored as it did, and turn the best opportunity "
        "into an evidence-backed brief. Every factual claim must cite customer feedback verbatim."
    )
    ui.show_flash()

    product = ui.active_product()
    if not product:
        return
    try:
        vibe = load_vibe_config(product.vibe_key or "saas")
    except Exception as exc:
        st.error(f"Failed to load Product Vibe: {exc}")
        st.stop()

    service = BriefService(vibe=vibe)
    opportunities = list_opportunity_workspace(product.product_id)

    st.header("1 · Ranked opportunities")
    render_scoring_controls(product.product_id, bool(opportunities))
    if not opportunities:
        return
    opportunity_id = render_rankings(opportunities)
    opp = next(o for o in opportunities if o["opportunity_id"] == opportunity_id)
    render_score_breakdown(opp)

    st.divider()
    st.header(f"2 · Opportunity brief — {opp['problem_title']}")
    briefs = service.list_for_opportunity(opportunity_id)
    if not briefs:
        st.info("No brief yet for this opportunity.")
        render_generate(service, opportunity_id, vibe, "✨ Generate opportunity brief")
        return

    ids = [b.brief_id for b in briefs]
    chosen = st.session_state.get("brief_page_brief")
    if len(briefs) > 1:
        chosen = st.selectbox(
            "Brief version",
            ids,
            index=ids.index(chosen) if chosen in ids else 0,
            format_func=lambda bid: next(f"Brief #{b.brief_id} ({b.status})" for b in briefs if b.brief_id == bid),
        )
    brief = next((b for b in briefs if b.brief_id == chosen), briefs[0])
    render_brief(service, brief)

    st.divider()
    with st.expander("Generate a new brief version"):
        st.caption("Creates a new draft from the current cluster evidence; existing briefs are kept.")
        render_generate(service, opportunity_id, vibe, "✨ Generate new version")


if __name__ == "__main__":
    main()
