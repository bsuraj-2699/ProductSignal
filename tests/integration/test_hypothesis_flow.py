"""
End-to-end: PRD core journey steps 12-17 on a real SQLite database.

cluster → deterministic scoring → brief (generate, review, approve)
→ hypothesis (generate, edit, review, approve) → actual results → export
→ draft PRD (generate, edit, approve, export).
"""

from productsignal.briefs import BriefService
from productsignal.evidence import format_citation
from productsignal.experiments import ExperimentService, to_markdown
from productsignal.llm import FakeProvider
from productsignal.prds import PRDService
from productsignal.prds import to_markdown as prd_markdown
from productsignal.scoring.service import ScoringService

from tests.unit.experiments.conftest import brief_response, hypothesis_response
from tests.unit.prds.test_prd_service import prd_response


def test_cluster_to_measured_experiment(seeded_db):
    db_path, fb = seeded_db["db_path"], seeded_db["feedback_ids"]

    scoring = ScoringService().score_all_clusters(seeded_db["product_id"])
    opportunity_id = scoring.opportunity_ids[0]

    briefs = BriefService(db_path=db_path)
    brief = briefs.generate(opportunity_id, FakeProvider(responses=[brief_response(fb)]))
    briefs.transition(brief.brief_id, "reviewed", "pm")
    briefs.transition(brief.brief_id, "approved", "pm")

    experiments = ExperimentService(db_path=db_path)
    exp = experiments.generate_and_store(brief.brief_id, FakeProvider(responses=[hypothesis_response(fb)]))
    exp = experiments.update_section(
        exp.experiment_id,
        "hypothesis_statement",
        "If we add a guided setup, then setup completion will rise for new SMB customers "
        f"{format_citation(fb[2], 'needs a guided setup')}.",
        "pm",
    )
    experiments.transition(exp.experiment_id, "reviewed", "pm")
    experiments.approve_experiment(exp.experiment_id, "pm")
    exp = experiments.record_actual_results(exp.experiment_id, {"Automation setup completion rate": "61%"}, "pm")

    assert exp.status == "approved"
    assert experiments.user_defined_components(exp) == {"hypothesis_statement"}
    evidence = experiments.evidence_details(exp)
    assert all(e["quote"] in e["feedback_text"] for e in evidence)
    markdown = to_markdown(exp, evidence)
    assert "61%" in markdown and "(suggested)" in markdown

    # Step 16-17: draft PRD from the approved brief + hypothesis, edit, approve, export
    prds = PRDService(db_path=db_path)
    prd = prds.generate(brief.brief_id, FakeProvider(responses=[prd_response(fb)]), experiment_id=exp.experiment_id)
    prd = prds.update_section(prd.prd_id, "open_questions", "- Baseline completion rate?", "pm")
    prds.transition(prd.prd_id, "reviewed", "pm")
    prd = prds.transition(prd.prd_id, "approved", "pm")
    assert prd.status == "approved" and "FlowDesk" in prd.sections["product_context"]
    assert "## Open questions" in prd_markdown(prd, prds.evidence_details(prd))
