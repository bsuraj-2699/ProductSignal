"""
Experiment Hypothesis page (PRD Feature 7, spec 009; core journey steps 16-17).

Turns an approved opportunity brief into a testable hypothesis, lets a PM
review and edit it, approve it once evidence checks pass, record actual
measured results, and export it as Markdown. AI-suggested design, user edits
and actual results are always labelled distinctly (FR-007, FR-024).
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from productsignal.app import review_ui as ui
from productsignal.briefs import SECTION_TITLES as BRIEF_TITLES
from productsignal.briefs import BriefService
from productsignal.config import load_vibe_config
from productsignal.db.connection import get_connection
from productsignal.evidence import EDITABLE_STATUSES, InvalidTransitionError
from productsignal.experiments import (
    COMPONENT_TITLES,
    ExperimentError,
    ExperimentService,
    to_markdown,
)

st.set_page_config(page_title="Experiment Hypothesis - ProductSignal", page_icon="🧪", layout="wide")


def cluster_titles(opportunity_ids):
    if not opportunity_ids:
        return {}
    placeholders = ",".join("?" for _ in opportunity_ids)
    with get_connection() as conn:
        rows = conn.execute(
            f"""SELECT o.opportunity_id, c.problem_title, o.opportunity_score
                FROM opportunities o JOIN clusters c ON c.cluster_id = o.cluster_id
                WHERE o.opportunity_id IN ({placeholders})""",
            list(opportunity_ids),
        ).fetchall()
    return {r["opportunity_id"]: (r["problem_title"], r["opportunity_score"]) for r in rows}


def select_brief(briefs):
    titles = cluster_titles({b.opportunity_id for b in briefs})

    def label(brief_id):
        b = next(x for x in briefs if x.brief_id == brief_id)
        title, score = titles.get(b.opportunity_id, (f"Opportunity {b.opportunity_id}", 0))
        return f"Brief #{b.brief_id} · {title} ({score or 0:.1f})"

    ids = [b.brief_id for b in briefs]
    current = st.session_state.get("hypothesis_page_brief")
    chosen = st.selectbox("Approved opportunity brief", ids, index=ids.index(current) if current in ids else 0, format_func=label)
    st.session_state["hypothesis_page_brief"] = chosen
    return next(b for b in briefs if b.brief_id == chosen)


def render_generate(service, brief_id, vibe, label):
    if st.button(label, type="primary", key=f"generate_hypothesis_{brief_id}"):
        try:
            provider = ui.get_provider(vibe)
        except Exception as exc:
            st.error(f"❌ Cannot create LLM provider ({vibe.provider.name}): {exc}")
            st.info(f"Check that {vibe.provider.api_key_env} is set in your .env file.")
            return
        with st.spinner(f"Generating hypothesis with {vibe.provider.name}…"):
            try:
                exp = service.generate_and_store(brief_id, provider, user=ui.DEFAULT_USER)
            except ExperimentError as exc:
                st.error(f"❌ Hypothesis generation failed: {exc}")
                st.caption("Nothing was saved. You can retry.")
                return
        st.session_state["hypothesis_page_experiment"] = exp.experiment_id
        ui.flash("Hypothesis generated as a draft. Review the evidence before approving.")
        st.rerun()


def render_component(service, exp, name, user_defined):
    if name in ("problem_statement", "hypothesis_statement"):
        tag = ":blue-badge[Fact — citations required]"
    elif name in user_defined:
        tag = ":green-badge[✏️ User-defined]"
    else:
        tag = ":gray-badge[🤖 AI-suggested]"
    text = exp.get_components()[name]
    rendered = None
    if name == "secondary_metrics":
        rendered = "\n".join(f"- {ui.render_cited_text(m)}" for m in exp.secondary_metrics) or "_none_"
    ui.render_editable_section(
        edit_key=f"exp_edit_{exp.experiment_id}_{name}",
        title=COMPONENT_TITLES[name],
        tag=tag,
        text=text,
        editable=exp.status in EDITABLE_STATUSES,
        on_save=lambda new: service.update_section(exp.experiment_id, name, new, ui.DEFAULT_USER),
        rendered=rendered,
        help_text="One metric per line." if name == "secondary_metrics" else None,
    )


def render_actual_results(service, exp):
    st.subheader("📏 Actual results")
    st.caption("Measured outcomes from running the experiment — kept separate from the suggested design above.")
    if exp.actual_results:
        st.dataframe(
            [
                {"Metric": r.metric, "Actual value": r.value, "Recorded": r.recorded_at[:10], "By": r.recorded_by, "Notes": r.notes or ""}
                for r in exp.actual_results
            ],
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("No actual results recorded yet.")

    if exp.status != "approved":
        st.caption("Results can be recorded once the hypothesis is approved and the experiment has run.")
        return

    metrics = [exp.primary_metric, *exp.secondary_metrics]
    with st.form(f"record_results_{exp.experiment_id}", clear_on_submit=True):
        st.markdown("**Record measured values** (leave blank to skip a metric)")
        values = {m: st.text_input(m, key=f"actual_{exp.experiment_id}_{i}") for i, m in enumerate(metrics)}
        notes = st.text_input("Notes (optional)", placeholder="e.g. 4-week A/B test, n=1,240 accounts")
        if st.form_submit_button("Save actual results"):
            filled = {m: v for m, v in values.items() if v.strip()}
            if not filled:
                st.warning("Enter at least one measured value.")
                return
            try:
                service.record_actual_results(exp.experiment_id, filled, ui.DEFAULT_USER, notes=notes)
            except (InvalidTransitionError, ValueError) as exc:
                st.error(str(exc))
                return
            ui.flash(f"Recorded {len(filled)} actual result(s).")
            st.rerun()


def render_experiment(service, exp):
    validation = service.validate(exp)
    user_defined = service.user_defined_components(exp)

    header, actions = st.columns([2, 3])
    with header:
        st.markdown(f"### Hypothesis #{exp.experiment_id} {ui.STATUS_BADGES[exp.status]}")
        meta = exp.generation_metadata
        if meta:
            st.caption(f"Generated with {meta.get('provider')} / {meta.get('model')} · {meta.get('prompt_version')}")
    with actions:
        def _transition(target):
            try:
                service.transition(exp.experiment_id, target, ui.DEFAULT_USER)
            except (ExperimentError, InvalidTransitionError) as exc:
                st.error(str(exc))
                return
            ui.flash(f"Hypothesis moved to {target}.")
            st.rerun()

        ui.render_transition_buttons(
            exp.status,
            key_prefix=f"exp_{exp.experiment_id}",
            on_transition=_transition,
            approve_blocked_reason=None if validation.is_valid else "Fix the evidence issues before approving.",
        )

    ui.render_validation_panel(validation, "the hypothesis cannot be approved until they are fixed.")

    main, side = st.columns([3, 2])
    with main:
        for name in ("problem_statement", "hypothesis_statement"):
            render_component(service, exp, name, user_defined)
        st.divider()
        st.subheader("🧭 Suggested experiment")
        st.caption("AI-suggested design for the team to validate — these are not measured results.")
        for name in ("target_segment", "primary_metric", "secondary_metrics", "test_approach", "guardrails"):
            render_component(service, exp, name, user_defined)
        st.divider()
        render_actual_results(service, exp)
    with side:
        evidence = service.evidence_details(exp)
        ui.render_evidence_panel(evidence)
        ui.render_version_history(exp.version_history)
        st.download_button(
            "⬇️ Export as Markdown",
            data=to_markdown(exp, evidence, include_history=True),
            file_name=f"experiment_hypothesis_{exp.experiment_id}.md",
            mime="text/markdown",
            use_container_width=True,
        )


def main():
    ui.ensure_database()
    ui.render_sidebar()

    st.title("🧪 Experiment Hypothesis")
    st.markdown(
        "Convert an approved opportunity brief into a testable experiment hypothesis. "
        "Problem and hypothesis claims must cite customer feedback; the experiment design is a suggestion "
        "until you record actual results."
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
        st.info("No approved opportunity briefs yet. Hypotheses are generated from approved briefs only.")
        ui.page_link("pages/5_Opportunity_Briefs.py", label="Go to Opportunities & Briefs", icon="📋")
        return

    brief = select_brief(briefs)
    with st.expander("Source brief", expanded=False):
        for name in ("problem_statement", "customer_impact", "frequency_and_severity", "affected_segments"):
            st.markdown(f"**{BRIEF_TITLES[name]}**")
            st.markdown(ui.render_cited_text(brief.sections[name]))

    service = ExperimentService(vibe=vibe)
    experiments = service.list_for_brief(brief.brief_id)
    if not experiments:
        st.info("No hypothesis yet for this brief.")
        render_generate(service, brief.brief_id, vibe, "✨ Generate experiment hypothesis")
        return

    ids = [e.experiment_id for e in experiments]
    chosen = st.session_state.get("hypothesis_page_experiment")
    if len(experiments) > 1:
        chosen = st.selectbox(
            "Hypothesis version",
            ids,
            index=ids.index(chosen) if chosen in ids else 0,
            format_func=lambda eid: next(f"Hypothesis #{e.experiment_id} ({e.status})" for e in experiments if e.experiment_id == eid),
        )
    exp = next((e for e in experiments if e.experiment_id == chosen), experiments[0])
    st.divider()
    render_experiment(service, exp)

    st.divider()
    with st.expander("Generate a new hypothesis version"):
        st.caption("Creates a new draft from the same approved brief; existing hypotheses are kept.")
        render_generate(service, brief.brief_id, vibe, "✨ Generate new version")


if __name__ == "__main__":
    main()
