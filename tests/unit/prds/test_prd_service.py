"""
Tests for Draft PRD generation and editing (PRD V2 Feature 8 / STATUS Feature 11).

Requirements (ProductSignal_PRD_V2.md §6 Feature 8, §8 steps 16-17, §14):
- 10 generated sections; editable.
- Must use the saved product context and an approved opportunity brief.
- Users edit and export the final document; editing effort is measurable.
"""

import json

import pytest

from productsignal.briefs import BriefService
from productsignal.evidence import InvalidTransitionError, format_citation
from productsignal.experiments import ExperimentService
from productsignal.llm import FakeProvider, LLMTimeoutError
from productsignal.prds import (
    PRD_SECTIONS,
    BriefNotApprovedError,
    PRDGenerationError,
    PRDNotFoundError,
    PRDService,
    PRDValidationError,
    to_markdown,
)
from productsignal.prds.prompting import LLM_SECTIONS, build_prd_prompt

from tests.unit.experiments.conftest import brief_response, hypothesis_response


def prd_response(fb_ids, **overrides):
    body = {
        "problem_statement": (
            "New customers cannot configure automations without help "
            f"{format_citation(fb_ids[0], 'Setting up automations is confusing')}."
        ),
        "user_personas": ["Ops admin at an SMB setting up first automations", "Enterprise workflow owner"],
        "goals_and_non_goals": "Goals: raise setup completion.\nNon-goals: redesign the trigger engine.",
        "user_stories": ["As an ops admin, I want a guided setup so that I can launch my first automation."],
        "functional_requirements": ["FR1: Step-by-step setup wizard", "FR2: Inline trigger validation"],
        "acceptance_criteria": ["Wizard completes a working automation in under 10 minutes"],
        "success_metrics": ["Automation setup completion rate", "Automation-related support tickets"],
        "risks_and_dependencies": "[ASSUMPTION] Experts may skip the wizard. Depends on the trigger API.",
        "open_questions": ["What is the current setup completion baseline? (unknown)"],
    }
    body.update(overrides)
    return json.dumps(body)


@pytest.fixture
def approved(scored_db):
    """Approved brief plus an approved hypothesis for it."""
    db_path, fb = scored_db["db_path"], scored_db["feedback_ids"]
    briefs = BriefService(db_path=db_path)
    brief = briefs.generate(scored_db["opportunity_id"], FakeProvider(responses=[brief_response(fb)]))
    briefs.transition(brief.brief_id, "reviewed", "pm")
    briefs.transition(brief.brief_id, "approved", "pm")
    experiments = ExperimentService(db_path=db_path)
    exp = experiments.generate_and_store(brief.brief_id, FakeProvider(responses=[hypothesis_response(fb)]))
    experiments.transition(exp.experiment_id, "reviewed", "pm")
    experiments.approve_experiment(exp.experiment_id, "pm")
    return {**scored_db, "brief_id": brief.brief_id, "experiment_id": exp.experiment_id}


@pytest.fixture
def service(approved):
    return PRDService(db_path=approved["db_path"])


def generate(service, db, experiment=True, **overrides):
    provider = FakeProvider(responses=[prd_response(db["feedback_ids"], **overrides)])
    prd = service.generate(db["brief_id"], provider, experiment_id=db["experiment_id"] if experiment else None)
    return prd, provider


class TestPrompt:
    def test_prompt_uses_product_context_brief_and_hypothesis(self, service, approved):
        context = service.load_context(approved["brief_id"], approved["experiment_id"])
        system, user = build_prd_prompt(context)
        assert "FlowDesk" in user and "Operations teams at SMBs" in user  # saved product context
        assert "Automation setup is confusing" in user  # approved brief
        assert "Automation setup completion rate" in user  # approved hypothesis metric
        assert "unknown" in system.lower()
        for section in LLM_SECTIONS:
            assert section in user

    def test_prompt_without_hypothesis(self, service, approved):
        _, user = build_prd_prompt(service.load_context(approved["brief_id"]))
        assert "No approved experiment hypothesis" in user


class TestGenerate:
    def test_all_ten_sections_as_draft(self, service, approved):
        prd, provider = generate(service, approved)
        assert prd.status == "draft"
        assert list(prd.sections) == PRD_SECTIONS
        assert all(prd.sections[s].strip() for s in PRD_SECTIONS)
        assert provider.recorded_requests[0].temperature == pytest.approx(0.1)

    def test_links(self, service, approved):
        prd, _ = generate(service, approved)
        assert prd.opportunity_brief_id == approved["brief_id"]
        assert prd.experiment_id == approved["experiment_id"]
        assert prd.opportunity_id == approved["opportunity_id"]
        assert prd.product_id == approved["product_id"]

    def test_product_context_section_is_deterministic(self, service, approved):
        prd, _ = generate(service, approved)
        ctx = prd.sections["product_context"]
        assert "FlowDesk" in ctx and "Workflow automation" in ctx and "Operations teams at SMBs" in ctx

    def test_list_values_become_markdown_lists(self, service, approved):
        prd, _ = generate(service, approved)
        assert prd.sections["functional_requirements"] == "- FR1: Step-by-step setup wizard\n- FR2: Inline trigger validation"

    def test_valid_prd_and_evidence(self, service, approved):
        prd, _ = generate(service, approved)
        result = service.validate(prd)
        assert result.is_valid, result.unsupported_claims
        assert prd.evidence_references[0]["supports"] == "problem_statement"

    def test_without_hypothesis(self, service, approved):
        prd, _ = generate(service, approved, experiment=False)
        assert prd.experiment_id is None

    def test_rejects_unapproved_brief(self, scored_db):
        fb = scored_db["feedback_ids"]
        brief = BriefService(db_path=scored_db["db_path"]).generate(
            scored_db["opportunity_id"], FakeProvider(responses=[brief_response(fb)])
        )
        provider = FakeProvider(responses=[prd_response(fb)])
        with pytest.raises(BriefNotApprovedError):
            PRDService(db_path=scored_db["db_path"]).generate(brief.brief_id, provider)
        assert provider.recorded_requests == []

    def test_rejects_hypothesis_from_other_brief_or_unapproved(self, service, approved):
        fb = approved["feedback_ids"]
        draft = ExperimentService(db_path=approved["db_path"]).generate_and_store(
            approved["brief_id"], FakeProvider(responses=[hypothesis_response(fb)])
        )
        with pytest.raises(BriefNotApprovedError, match="approved"):
            service.generate(approved["brief_id"], FakeProvider(responses=[prd_response(fb)]), experiment_id=draft.experiment_id)
        with pytest.raises(BriefNotApprovedError):
            service.generate(approved["brief_id"], FakeProvider(responses=[prd_response(fb)]), experiment_id=987654)

    def test_bad_output_and_provider_errors(self, service, approved):
        with pytest.raises(PRDGenerationError, match="JSON"):
            service.generate(approved["brief_id"], FakeProvider(responses=["no"]))
        body = json.loads(prd_response(approved["feedback_ids"]))
        del body["user_stories"]
        with pytest.raises(PRDGenerationError, match="user_stories"):
            service.generate(approved["brief_id"], FakeProvider(responses=[json.dumps(body)]))
        with pytest.raises(PRDGenerationError, match="timed out"):
            service.generate(approved["brief_id"], FakeProvider(responses=[LLMTimeoutError("slow")]))
        assert service.list_for_brief(approved["brief_id"]) == []

    def test_uncited_problem_statement_flagged(self, service, approved):
        prd, _ = generate(service, approved, problem_statement="Automations are hard for everyone.")
        assert not service.validate(prd).is_valid


class TestEditing:
    def test_edit_records_history(self, service, approved):
        prd, _ = generate(service, approved)
        updated = service.update_section(prd.prd_id, "open_questions", "- Baseline completion rate?", "pm")
        assert updated.sections["open_questions"] == "- Baseline completion rate?"
        assert updated.version_history[-1]["changes"]["open_questions"]["new"] == "- Baseline completion rate?"

    def test_product_context_editable(self, service, approved):
        prd, _ = generate(service, approved)
        updated = service.update_section(prd.prd_id, "product_context", "Edited context.", "pm")
        assert updated.sections["product_context"] == "Edited context."

    def test_unknown_section(self, service, approved):
        prd, _ = generate(service, approved)
        with pytest.raises(ValueError):
            service.update_section(prd.prd_id, "budget", "x", "pm")

    def test_editing_effort(self, service, approved):
        prd, _ = generate(service, approved)
        assert service.editing_effort(prd)["sections_edited"] == 0
        service.update_section(prd.prd_id, "open_questions", "Q1", "pm")
        updated = service.update_section(prd.prd_id, "open_questions", "Q1 and Q2", "pm")
        effort = service.editing_effort(updated)
        assert effort["sections_edited"] == 1
        assert effort["edit_events"] == 2
        assert effort["total_sections"] == 10
        assert 0 < effort["changed_ratio"] <= 1

    def test_missing_prd(self, service):
        with pytest.raises(PRDNotFoundError):
            service.update_section(5555, "open_questions", "x", "pm")


class TestWorkflowAndExport:
    def test_workflow(self, service, approved):
        prd, _ = generate(service, approved)
        with pytest.raises(InvalidTransitionError):
            service.transition(prd.prd_id, "approved", "pm")
        service.transition(prd.prd_id, "reviewed", "pm")
        approved_prd = service.transition(prd.prd_id, "approved", "pm")
        assert approved_prd.status == "approved"
        with pytest.raises(InvalidTransitionError):
            service.update_section(prd.prd_id, "open_questions", "x", "pm")

    def test_cannot_approve_with_unsupported_claims(self, service, approved):
        prd, _ = generate(service, approved, problem_statement="Automations are hard for everyone.")
        service.transition(prd.prd_id, "reviewed", "pm")
        with pytest.raises(PRDValidationError, match="evidence"):
            service.transition(prd.prd_id, "approved", "pm")

    def test_list_queries(self, service, approved):
        prd, _ = generate(service, approved)
        assert [p.prd_id for p in service.list_for_product(approved["product_id"])] == [prd.prd_id]
        assert service.list_for_product(approved["product_id"], status="approved") == []

    def test_markdown_export(self, service, approved):
        prd, _ = generate(service, approved)
        md = to_markdown(prd, service.evidence_details(prd), title="Guided automation setup")
        assert md.startswith("# PRD: Guided automation setup")
        for heading in ("## Problem statement", "## Product context", "## Open questions", "## Evidence"):
            assert heading in md
        assert "FEEDBACK_ID" not in md.split("## Evidence")[0]  # citations rendered readably
        assert "Status: draft" in md
