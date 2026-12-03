"""
AppTest regression tests for the Opportunity Briefs (5) and Experiment
Hypothesis (6) pages, run against an isolated seeded database with the LLM
provider replaced by the deterministic FakeProvider.
"""

from pathlib import Path

import pytest

from productsignal.briefs import BriefService
from productsignal.experiments import ExperimentService
from productsignal.llm import FakeProvider

from tests.unit.experiments.conftest import brief_response, hypothesis_response

PAGES = Path(__file__).parent.parent / "src" / "productsignal" / "app" / "pages"
BRIEFS_PAGE = PAGES / "5_Opportunity_Briefs.py"
HYPOTHESIS_PAGE = PAGES / "6_Experiment_Hypothesis.py"


class FakeProduct:
    def __init__(self, product_id):
        self.product_id = product_id
        self.name = "FlowDesk"
        self.product_type = "service_based"
        self.category = "saas"
        self.vibe_key = "saas"


def make_app(page, product_id=None):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(page), default_timeout=60)
    at.session_state["active_product"] = FakeProduct(product_id) if product_id else None
    return at


def run(target):
    """Run an AppTest, or the AppTest behind a clicked/edited widget."""
    app = target.run()
    assert not app.exception, [e.value for e in app.exception]
    return app


def patch_provider(monkeypatch, *responses):
    provider = FakeProvider(responses=list(responses))
    monkeypatch.setattr("productsignal.app.review_ui.get_provider", lambda vibe: provider)
    return provider


def markdown_text(at):
    return "\n".join(m.value for m in at.markdown)


# ----------------------------------------------------------------- briefs page


@pytest.mark.parametrize("page", [BRIEFS_PAGE, HYPOTHESIS_PAGE])
def test_pages_require_active_product(page, seeded_db):
    at = run(make_app(page))
    assert any("No active project" in w.value for w in at.warning)


def test_score_then_generate_review_and_approve_brief(seeded_db, monkeypatch):
    pid = seeded_db["product_id"]
    at = run(make_app(BRIEFS_PAGE, pid))
    assert any("No scored opportunities" in i.value for i in at.info)

    run(at.button[0].click())  # Score opportunities
    assert any("Automation setup is confusing" in str(df.value) for df in at.dataframe)
    assert any(m.label == "Opportunity score" for m in at.metric)

    patch_provider(monkeypatch, brief_response(seeded_db["feedback_ids"]))
    opp_id = at.session_state["brief_page_opportunity"]
    run(at.button(key=f"generate_brief_{opp_id}").click())
    brief_id = BriefService().list_for_opportunity(opp_id)[0].brief_id
    assert "Draft" in markdown_text(at)
    assert any("Evidence checks pass" in s.value for s in at.success)

    run(at.button(key=f"brief_{brief_id}_to_reviewed").click())
    run(at.button(key=f"brief_{brief_id}_to_approved").click())
    assert BriefService().get(brief_id).status == "approved"


def test_brief_generation_failure_shows_error(scored_db, monkeypatch):
    patch_provider(monkeypatch, "this is not json")
    at = run(make_app(BRIEFS_PAGE, scored_db["product_id"]))
    run(at.button(key=f"generate_brief_{scored_db['opportunity_id']}").click())
    assert any("Brief generation failed" in e.value for e in at.error)
    assert BriefService().list_for_opportunity(scored_db["opportunity_id"]) == []


def test_invalid_brief_cannot_be_approved_in_ui(scored_db, monkeypatch):
    import json

    body = json.loads(brief_response(scored_db["feedback_ids"]))
    body["problem_statement"] = "Customers dislike automations a lot."
    service = BriefService()
    brief = service.generate(scored_db["opportunity_id"], FakeProvider(responses=[json.dumps(body)]))
    service.transition(brief.brief_id, "reviewed", "pm")

    at = run(make_app(BRIEFS_PAGE, scored_db["product_id"]))
    assert any("evidence issue" in e.value for e in at.error)
    assert at.button(key=f"brief_{brief.brief_id}_to_approved").disabled


def test_edit_brief_section(scored_db, monkeypatch):
    brief = BriefService().generate(
        scored_db["opportunity_id"], FakeProvider(responses=[brief_response(scored_db["feedback_ids"])])
    )
    at = run(make_app(BRIEFS_PAGE, scored_db["product_id"]))
    key = f"brief_edit_{brief.brief_id}_suggested_next_steps"
    run(at.button(key=f"{key}_open").click())
    at.text_area(key=f"{key}_text").set_value("Run five customer interviews.")
    run(at.button(key=f"{key}_save").click())
    assert BriefService().get(brief.brief_id).sections["suggested_next_steps"] == "Run five customer interviews."


# ------------------------------------------------------------- hypothesis page


@pytest.fixture
def approved_brief_db(scored_db):
    service = BriefService()
    brief = service.generate(
        scored_db["opportunity_id"], FakeProvider(responses=[brief_response(scored_db["feedback_ids"])])
    )
    service.transition(brief.brief_id, "reviewed", "pm")
    service.transition(brief.brief_id, "approved", "pm")
    return {**scored_db, "brief_id": brief.brief_id}


def test_hypothesis_page_needs_approved_brief(scored_db):
    at = run(make_app(HYPOTHESIS_PAGE, scored_db["product_id"]))
    assert any("No approved opportunity briefs" in i.value for i in at.info)


def test_generate_approve_and_record_results(approved_brief_db, monkeypatch):
    db = approved_brief_db
    patch_provider(monkeypatch, hypothesis_response(db["feedback_ids"]))
    at = run(make_app(HYPOTHESIS_PAGE, db["product_id"]))
    run(at.button(key=f"generate_hypothesis_{db['brief_id']}").click())

    exp = ExperimentService().list_for_brief(db["brief_id"])[0]
    assert "AI-suggested" in markdown_text(at)
    assert any("Suggested experiment" in s.value for s in at.subheader)
    assert any("No actual results recorded yet" in i.value for i in at.info)

    run(at.button(key=f"exp_{exp.experiment_id}_to_reviewed").click())
    run(at.button(key=f"exp_{exp.experiment_id}_to_approved").click())
    assert ExperimentService().get_experiment(exp.experiment_id).status == "approved"

    at.text_input(key=f"actual_{exp.experiment_id}_0").set_value("63%")
    run(at.button[[b.label for b in at.button].index("Save actual results")].click())
    stored = ExperimentService().get_experiment(exp.experiment_id)
    assert [(r.metric, r.value) for r in stored.actual_results] == [("Automation setup completion rate", "63%")]


def test_user_edit_relabels_component(approved_brief_db, monkeypatch):
    db = approved_brief_db
    exp = ExperimentService().generate_and_store(
        db["brief_id"], FakeProvider(responses=[hypothesis_response(db["feedback_ids"])])
    )
    at = run(make_app(HYPOTHESIS_PAGE, db["product_id"]))
    key = f"exp_edit_{exp.experiment_id}_primary_metric"
    run(at.button(key=f"{key}_open").click())
    at.text_area(key=f"{key}_text").set_value("7-day setup completion rate")
    run(at.button(key=f"{key}_save").click())
    assert "User-defined" in markdown_text(at)
    assert ExperimentService().get_experiment(exp.experiment_id).primary_metric == "7-day setup completion rate"


def test_provider_error_preserves_state(approved_brief_db, monkeypatch):
    from productsignal.llm import LLMConnectionError

    db = approved_brief_db
    patch_provider(monkeypatch, LLMConnectionError("provider unreachable"))
    at = run(make_app(HYPOTHESIS_PAGE, db["product_id"]))
    run(at.button(key=f"generate_hypothesis_{db['brief_id']}").click())
    assert any("provider unreachable" in e.value for e in at.error)
    assert ExperimentService().list_for_brief(db["brief_id"]) == []


def test_page_links_resolve_from_real_entrypoint(approved_brief_db):
    """Run the briefs page as the real app does (Home.py entrypoint) so the
    st.page_link targets are resolved for real, not via the test fallback."""
    from streamlit.testing.v1 import AppTest

    home = PAGES.parent / "Home.py"
    at = AppTest.from_file(str(home), default_timeout=60)
    at.session_state["active_product"] = FakeProduct(approved_brief_db["product_id"])
    at.session_state["db_initialized"] = True
    at.switch_page("pages/5_Opportunity_Briefs.py")
    app = run(at)
    assert not any("open it from the sidebar" in c.value for c in app.caption)


# ------------------------------------------------------------------- PRD page

PRD_PAGE = PAGES / "7_PRD_Editor.py"


def test_prd_page_requires_approved_brief(scored_db):
    at = run(make_app(PRD_PAGE, scored_db["product_id"]))
    assert any("No approved opportunity briefs" in i.value for i in at.info)


def test_generate_edit_approve_and_export_prd(approved_brief_db, monkeypatch):
    from productsignal.prds import PRDService
    from tests.unit.prds.test_prd_service import prd_response

    db = approved_brief_db
    patch_provider(monkeypatch, prd_response(db["feedback_ids"]))
    at = run(make_app(PRD_PAGE, db["product_id"]))
    assert at.selectbox(key="prd_page_hypothesis").value is None  # no approved hypothesis yet
    run(at.button(key=f"generate_prd_{db['brief_id']}").click())

    prd = PRDService().list_for_brief(db["brief_id"])[0]
    assert "From saved product context" in markdown_text(at)
    assert any(m.label == "Sections edited" and m.value == "0/10" for m in at.metric)

    key = f"prd_edit_{prd.prd_id}_open_questions"
    run(at.button(key=f"{key}_open").click())
    at.text_area(key=f"{key}_text").set_value("- What is the baseline completion rate?")
    run(at.button(key=f"{key}_save").click())
    assert any(m.label == "Sections edited" and m.value == "1/10" for m in at.metric)

    run(at.button(key=f"prd_{prd.prd_id}_to_reviewed").click())
    run(at.button(key=f"prd_{prd.prd_id}_to_approved").click())
    assert PRDService().get(prd.prd_id).status == "approved"
    assert any("Export as Markdown" in b.label for b in at.get("download_button"))


def test_prd_generation_failure(approved_brief_db, monkeypatch):
    from productsignal.prds import PRDService

    patch_provider(monkeypatch, "not json")
    at = run(make_app(PRD_PAGE, approved_brief_db["product_id"]))
    run(at.button(key=f"generate_prd_{approved_brief_db['brief_id']}").click())
    assert any("PRD generation failed" in e.value for e in at.error)
    assert PRDService().list_for_brief(approved_brief_db["brief_id"]) == []
