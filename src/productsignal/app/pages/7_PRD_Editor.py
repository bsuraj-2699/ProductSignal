"""
PRD Editor page (PRD V2 Feature 8 "Draft PRD Generator"; core journey 16-17).

Generates an editable 10-section draft PRD from an approved opportunity brief
and the saved product context (optionally informed by an approved experiment
hypothesis), lets the PM edit every section, approve it once evidence checks
pass, and export it as Markdown.
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from productsignal.app import review_ui as ui
from productsignal.briefs import BriefService
from productsignal.config import load_vibe_config
from productsignal.db.connection import get_connection
from productsignal.evidence import EDITABLE_STATUSES, InvalidTransitionError
from productsignal.experiments import ExperimentService
from productsignal.prds import (
    DETERMINISTIC_SECTIONS,
    EVIDENCE_REQUIRED_SECTIONS,
    PRD_SECTIONS,
    SECTION_TITLES,
    PRDError,
    PRDService,
    to_markdown,
)

st.set_page_config(page_title="PRD Editor - ProductSignal", page_icon="📝", layout="wide")


def brief_titles(briefs):
    ids = [b.opportunity_id for b in briefs]
    placeholders = ",".join("?" for _ in ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""SELECT o.opportunity_id, c.problem_title FROM opportunities o
                JOIN clusters c ON c.cluster_id = o.cluster_id
                WHERE o.opportunity_id IN ({placeholders})""",
            ids,
        ).fetchall()
    by_opp = {r["opportunity_id"]: r["problem_title"] for r in rows}
    return {b.brief_id: by_opp.get(b.opportunity_id, f"Opportunity {b.opportunity_id}") for b in briefs}


def render_generate(service, brief_id, experiment_id, vibe, label):
    if st.button(label, type="primary", key=f"generate_prd_{brief_id}"):
        try:
            provider = ui.get_provider(vibe)
        except Exception as exc:
            st.error(f"❌ Cannot create LLM provider ({vibe.provider.name}): {exc}")
            st.info(f"Check that {vibe.provider.api_key_env} is set in your .env file.")
            return
        with st.spinner(f"Drafting PRD with {vibe.provider.name}…"):
            try:
                prd = service.generate(brief_id, provider, experiment_id=experiment_id, user=ui.DEFAULT_USER)
            except PRDError as exc:
                st.error(f"❌ PRD generation failed: {exc}")
                st.caption("Nothing was saved. You can retry.")
                return
        st.session_state["prd_page_prd"] = prd.prd_id
        ui.flash("Draft PRD generated. Edit any section, then review and approve.")
        st.rerun()


def section_tag(name):
    if name in DETERMINISTIC_SECTIONS:
        return ":violet-badge[From saved product context]"
    if name in EVIDENCE_REQUIRED_SECTIONS:
        return ":blue-badge[Fact — citations required]"
    return ":gray-badge[Draft — edit freely]"


def render_prd(service, prd, title):
    validation = service.validate(prd)
    effort = service.editing_effort(prd)

    header, actions = st.columns([2, 3])
    with header:
        st.markdown(f"### PRD #{prd.prd_id} {ui.STATUS_BADGES[prd.status]}")
        meta = prd.generation_metadata
        source = f"Brief #{prd.opportunity_brief_id}" + (f" · Hypothesis #{prd.experiment_id}" if prd.experiment_id else " · no hypothesis linked")
        st.caption(f"{source} · {meta.get('provider')} / {meta.get('model')} · {meta.get('prompt_version')}")
    with actions:
        def _transition(target):
            try:
                service.transition(prd.prd_id, target, ui.DEFAULT_USER)
            except (PRDError, InvalidTransitionError) as exc:
                st.error(str(exc))
                return
            ui.flash(f"PRD moved to {target}.")
            st.rerun()

        ui.render_transition_buttons(
            prd.status,
            key_prefix=f"prd_{prd.prd_id}",
            on_transition=_transition,
            approve_blocked_reason=None if validation.is_valid else "Fix the evidence issues before approving.",
        )

    ui.render_validation_panel(validation, "the PRD cannot be approved until they are fixed.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Sections edited", f"{effort['sections_edited']}/{effort['total_sections']}")
    m2.metric("Edits made", effort["edit_events"])
    m3.metric("Draft changed", f"{effort['changed_ratio']:.0%}", help="Share of the generated text people changed (PRD editing effort).")

    main, side = st.columns([3, 2])
    with main:
        for name in PRD_SECTIONS:
            ui.render_editable_section(
                edit_key=f"prd_edit_{prd.prd_id}_{name}",
                title=SECTION_TITLES[name],
                tag=section_tag(name),
                text=prd.sections[name],
                editable=prd.status in EDITABLE_STATUSES,
                on_save=lambda text, name=name: service.update_section(prd.prd_id, name, text, ui.DEFAULT_USER),
            )
    with side:
        evidence = service.evidence_details(prd)
        st.download_button(
            "⬇️ Export as Markdown",
            data=to_markdown(prd, evidence, title=title),
            file_name=f"prd_{prd.prd_id}.md",
            mime="text/markdown",
            use_container_width=True,
            type="primary",
        )
        ui.render_evidence_panel(evidence)
        ui.render_version_history(prd.version_history)


def main():
    ui.ensure_database()
    ui.render_sidebar()

    st.title("📝 PRD Editor")
    st.markdown(
        "Draft an editable product requirements document from an approved opportunity brief and your saved "
        "product context. Every section can be edited; the problem statement must stay evidence-backed."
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

    briefs = BriefService(vibe=vibe).list_for_product(product.product_id, status="approved")
    if not briefs:
        st.info("No approved opportunity briefs yet. A PRD is drafted from an approved brief.")
        ui.page_link("pages/5_Opportunity_Briefs.py", label="Go to Opportunities & Briefs", icon="📋")
        return

    titles = brief_titles(briefs)
    ids = [b.brief_id for b in briefs]
    current = st.session_state.get("prd_page_brief")
    brief_id = st.selectbox(
        "Approved opportunity brief", ids, index=ids.index(current) if current in ids else 0,
        format_func=lambda bid: f"Brief #{bid} · {titles[bid]}",
    )
    st.session_state["prd_page_brief"] = brief_id

    service = PRDService(vibe=vibe)
    prds = service.list_for_brief(brief_id)

    approved_hypotheses = [e for e in ExperimentService(vibe=vibe).list_for_brief(brief_id) if e.status == "approved"]
    hypothesis_options = [None] + [e.experiment_id for e in approved_hypotheses]
    experiment_id = st.selectbox(
        "Inform success metrics with an approved experiment hypothesis (optional)",
        hypothesis_options,
        index=1 if len(hypothesis_options) > 1 else 0,
        format_func=lambda eid: "None" if eid is None else next(
            f"Hypothesis #{e.experiment_id}: {e.primary_metric}" for e in approved_hypotheses if e.experiment_id == eid
        ),
        key="prd_page_hypothesis",
    )

    if not prds:
        st.info("No PRD yet for this brief.")
        render_generate(service, brief_id, experiment_id, vibe, "✨ Generate draft PRD")
        return

    prd_ids = [p.prd_id for p in prds]
    chosen = st.session_state.get("prd_page_prd")
    if len(prds) > 1:
        chosen = st.selectbox(
            "PRD version", prd_ids, index=prd_ids.index(chosen) if chosen in prd_ids else 0,
            format_func=lambda pid: next(f"PRD #{p.prd_id} ({p.status})" for p in prds if p.prd_id == pid),
        )
    prd = next((p for p in prds if p.prd_id == chosen), prds[0])
    st.divider()
    render_prd(service, prd, titles[brief_id])

    st.divider()
    with st.expander("Generate a new PRD version"):
        st.caption("Creates a new draft from the same approved brief; existing PRDs and edits are kept.")
        render_generate(service, brief_id, experiment_id, vibe, "✨ Generate new version")


if __name__ == "__main__":
    main()
