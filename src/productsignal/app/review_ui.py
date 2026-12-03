"""
Streamlit components shared by the Opportunity Brief and Experiment Hypothesis
pages: sidebar, citation rendering, validation and evidence panels, review
workflow buttons, and version history.
"""

import re
from typing import Any, Callable, Dict, List, Optional

import streamlit as st
from streamlit.errors import StreamlitPageNotFoundError

from productsignal.db.connection import check_database_health
from productsignal.evidence import (
    ASSUMPTION_MARKER,
    SectionValidationResult,
    allowed_transitions,
)
from productsignal.evidence.citations import CITATION_PATTERN

DEFAULT_USER = "product_manager"

STATUS_BADGES = {
    "draft": ":gray-badge[Draft]",
    "reviewed": ":blue-badge[Reviewed]",
    "approved": ":green-badge[Approved]",
    "archived": ":orange-badge[Archived]",
}

_TRANSITION_LABELS = {
    "reviewed": ("✅ Mark reviewed", "secondary"),
    "draft": ("↩️ Send back to draft", "secondary"),
    "approved": ("🏁 Approve", "primary"),
    "archived": ("🗄️ Archive", "secondary"),
}


def ensure_database() -> None:
    if not st.session_state.get("db_initialized"):
        try:
            from productsignal.db.connection import initialize_database

            initialize_database()
            st.session_state.db_initialized = True
        except Exception as exc:  # surfaced to the user, page cannot continue
            st.error(f"❌ Database initialization failed: {exc}")
            st.stop()


def render_sidebar() -> None:
    with st.sidebar:
        st.title("📊 ProductSignal")
        st.caption("Customer Feedback Intelligence Platform")
        st.divider()
        health = check_database_health()
        if health["status"] == "healthy":
            st.success(f"🟢 Database: Connected ({health['table_count']} tables)")
        else:
            st.error(f"🔴 Database: {health['status']}")
        st.divider()
        product = st.session_state.get("active_product")
        if product:
            st.info(f"**Active Project:** {product.name}")
            st.caption(f"Type: {product.product_type} → {product.category}")
            st.caption(f"Vibe: {product.vibe_key}")
        else:
            st.warning("⚠️ No active project")
            st.caption("Create or select a project in Product Context")


def page_link(page: str, label: str, icon: str) -> None:
    """st.page_link that degrades to a hint when the page can't be resolved
    (e.g. a page run as its own entrypoint under streamlit.testing)."""
    try:
        st.page_link(page, label=label, icon=icon)
    except StreamlitPageNotFoundError:
        st.caption(f"{icon} {label} (open it from the sidebar)")


def active_product():
    product = st.session_state.get("active_product")
    if not product:
        st.warning("⚠️ No active project. Create or select a project in Product Context first.")
        page_link("Home.py", label="Go to Product Context", icon="🏠")
    return product


def get_provider(vibe):
    """Create the configured LLM provider (patched in page tests)."""
    from productsignal.llm import create_provider

    return create_provider(vibe.provider)


def _escape_md(text: str) -> str:
    return text.replace("$", r"\$")


def render_cited_text(text: str) -> str:
    """
    Markdown for generated text: citations become a feedback badge plus the
    quoted words, and [ASSUMPTION] labels become a visible badge.
    """
    if not text:
        return "_empty_"

    def _citation(match: re.Match) -> str:
        fid, quote = match.group(1), match.group(2).strip()
        return f' :blue-badge[FB {fid}] _“{_escape_md(quote)}”_'

    rendered = CITATION_PATTERN.sub(_citation, _escape_md(text))
    rendered = re.sub(re.escape(ASSUMPTION_MARKER), ":orange-badge[Assumption]", rendered, flags=re.IGNORECASE)
    return rendered


def render_validation_panel(result: SectionValidationResult, approve_note: str) -> None:
    if result.is_valid:
        st.success(
            f"✅ Evidence checks pass — coverage {result.evidence_coverage:.0%}, "
            f"{result.fact_count} cited claim(s), {result.assumption_count} labelled assumption(s)."
        )
        return
    issues = len(result.unsupported_claims) + len(result.missing_sections)
    st.error(f"⚠️ {issues} evidence issue(s) — {approve_note}")
    with st.expander("Show evidence issues", expanded=True):
        for name in result.missing_sections:
            st.markdown(f"- **{name}**: section is empty")
        for claim in result.unsupported_claims:
            where = "whole document" if claim["section"] == "*" else claim["section"]
            text = f" — “{_escape_md(claim['claim'])}”" if claim["claim"] else ""
            st.markdown(f"- **{where}**: {claim['reason']}{text}")
        st.caption(
            "Fix by citing feedback as [FEEDBACK_ID: <id>: \"verbatim quote\"] "
            "or by labelling the sentence [ASSUMPTION]."
        )


def render_evidence_panel(details: List[Dict[str, Any]]) -> None:
    st.subheader("🔎 Evidence")
    if not details:
        st.info("No verified evidence references yet.")
        return
    st.caption(f"{len(details)} verified reference(s). Quotes are checked verbatim against the original feedback.")
    for ref in details:
        meta = " · ".join(str(p) for p in (ref.get("source"), ref.get("customer_segment"), (ref.get("created_at") or "")[:10]) if p)
        with st.expander(f"FB {ref['feedback_id']} → {ref['supports']}: “{ref['quote'][:70]}”"):
            st.caption(meta or "no metadata")
            text = ref.get("feedback_text") or ""
            quote = ref["quote"]
            if quote in text:
                text = text.replace(quote, f"**{quote}**", 1)
            st.markdown(f"> {_escape_md(text)}")


def render_transition_buttons(
    status: str,
    key_prefix: str,
    on_transition: Callable[[str], None],
    approve_blocked_reason: Optional[str] = None,
) -> None:
    targets = [t for t in ("reviewed", "draft", "approved", "archived") if t in allowed_transitions(status)]
    if not targets:
        st.caption("No further status changes are available.")
        return
    cols = st.columns(len(targets))
    for col, target in zip(cols, targets):
        label, kind = _TRANSITION_LABELS[target]
        blocked = target == "approved" and approve_blocked_reason is not None
        if col.button(
            label,
            key=f"{key_prefix}_to_{target}",
            type=kind,
            disabled=blocked,
            help=approve_blocked_reason if blocked else None,
            use_container_width=True,
        ):
            on_transition(target)


def render_version_history(history: List[Dict[str, Any]]) -> None:
    with st.expander(f"🕓 Version history ({len(history)})"):
        if not history:
            st.caption("No changes recorded.")
        for snap in reversed(history):
            changes = snap.get("changes", {})
            if "status" in changes:
                summary = f"status {changes['status']['old']} → {changes['status']['new']}"
            elif changes.get("generated"):
                summary = "generated"
            elif "actual_results" in changes:
                summary = "recorded actual results"
            else:
                summary = "edited " + ", ".join(changes)
            st.markdown(f"- `{snap.get('timestamp', '')[:19]}` **{snap.get('user', '?')}** — {summary}")


def flash(message: str, kind: str = "success") -> None:
    """Queue a message to show after st.rerun()."""
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    pending = st.session_state.pop("_flash", None)
    if pending:
        kind, message = pending
        getattr(st, kind)(message)


def render_editable_section(
    edit_key: str,
    title: str,
    tag: str,
    text: str,
    editable: bool,
    on_save: Callable[[str], None],
    rendered: Optional[str] = None,
    help_text: Optional[str] = None,
) -> None:
    """
    A section heading with an Edit toggle. Widget keys: `{edit_key}_open`,
    `_text`, `_save`, `_cancel`. on_save raises ValueError/InvalidTransitionError
    to report a problem without leaving edit mode.
    """
    st.markdown(f"#### {title} {tag}")
    if st.session_state.get(edit_key):
        new_text = st.text_area(title, value=text, key=f"{edit_key}_text", height=160,
                                help=help_text, label_visibility="collapsed")
        c1, c2, _ = st.columns([1, 1, 6])
        if c1.button("💾 Save", key=f"{edit_key}_save"):
            try:
                on_save(new_text)
            except ValueError as exc:  # InvalidTransitionError is a ValueError
                st.error(str(exc))
                return
            st.session_state[edit_key] = False
            st.session_state.pop(f"{edit_key}_text", None)
            flash(f"Saved “{title}”.")
            st.rerun()
        if c2.button("Cancel", key=f"{edit_key}_cancel"):
            st.session_state[edit_key] = False
            st.session_state.pop(f"{edit_key}_text", None)
            st.rerun()
        return
    st.markdown(rendered if rendered is not None else render_cited_text(text))
    if editable and st.button("✏️ Edit", key=f"{edit_key}_open"):
        st.session_state[edit_key] = True
        st.rerun()
