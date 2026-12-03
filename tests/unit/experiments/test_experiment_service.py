"""Service, repository and review workflow tests for experiment hypotheses."""

import pytest

from productsignal.evidence import InvalidTransitionError, format_citation
from productsignal.experiments import (
    ExperimentNotFoundError,
    ExperimentRepository,
    ExperimentService,
    OpportunityBriefNotFoundError,
    ValidationError,
    to_markdown,
)
from productsignal.llm import FakeProvider

from .conftest import hypothesis_response


@pytest.fixture
def service(approved_brief):
    return ExperimentService(db_path=approved_brief["db_path"])


def generate(service, db, **overrides):
    provider = FakeProvider(responses=[hypothesis_response(db["feedback_ids"], **overrides)])
    return service.generate_and_store(db["brief_id"], provider)


class TestGenerateAndStore:
    def test_stores_draft_linked_to_brief_and_opportunity(self, service, approved_brief):
        exp = generate(service, approved_brief)
        stored = service.get_experiment(exp.experiment_id)
        assert stored.status == "draft"
        assert stored.opportunity_brief_id == approved_brief["brief_id"]
        assert stored.opportunity_id == approved_brief["opportunity_id"]
        assert stored.product_id == approved_brief["product_id"]

    def test_round_trips_all_components(self, service, approved_brief):
        exp = generate(service, approved_brief)
        stored = service.get_experiment(exp.experiment_id)
        assert stored.primary_metric == "Automation setup completion rate"
        assert stored.secondary_metrics == [
            "Automation-related support tickets", "Time to first working automation"
        ]
        assert "FEEDBACK_ID" in stored.problem_statement

    def test_evidence_references_stored(self, service, approved_brief):
        exp = generate(service, approved_brief)
        refs = service.get_experiment(exp.experiment_id).evidence_references
        assert {r.supports for r in refs} == {"problem_statement", "hypothesis_statement"}
        assert all(r.feedback_id in approved_brief["feedback_ids"] for r in refs)

    def test_rejects_unapproved_brief(self, draft_brief):
        service = ExperimentService(db_path=draft_brief["db_path"])
        provider = FakeProvider(responses=[hypothesis_response(draft_brief["feedback_ids"])])
        with pytest.raises(OpportunityBriefNotFoundError, match="approved"):
            service.generate_and_store(draft_brief["brief_id"], provider)
        assert provider.recorded_requests == []  # no LLM call wasted

    def test_rejects_missing_brief(self, service):
        with pytest.raises(OpportunityBriefNotFoundError):
            service.generate_and_store(123456, FakeProvider(responses=["{}"]))

    def test_invalid_output_stores_nothing(self, service, approved_brief):
        with pytest.raises(ValidationError):
            service.generate_and_store(approved_brief["brief_id"], FakeProvider(responses=["nope"]))
        assert service.list_experiments(approved_brief["product_id"]) == []

    def test_repository_create_persists_content(self, service, approved_brief):
        """Regression: create() inserted hardcoded placeholder values."""
        exp = generate(service, approved_brief)
        raw = ExperimentRepository(approved_brief["db_path"]).get(exp.experiment_id)
        assert raw.hypothesis_statement.startswith("If we introduce guided automation setup")


class TestEditing:
    def test_update_section_records_history_and_user_defined(self, service, approved_brief):
        exp = generate(service, approved_brief)
        updated = service.update_section(exp.experiment_id, "primary_metric", "Setup completion within 7 days", "pm")
        assert updated.primary_metric == "Setup completion within 7 days"
        change = updated.version_history[-1]["changes"]["primary_metric"]
        assert change == {"old": "Automation setup completion rate", "new": "Setup completion within 7 days"}
        assert service.user_defined_components(updated) == {"primary_metric"}

    def test_secondary_metrics_edit_accepts_lines(self, service, approved_brief):
        exp = generate(service, approved_brief)
        updated = service.update_section(exp.experiment_id, "secondary_metrics", "A\n\nB\n", "pm")
        assert updated.secondary_metrics == ["A", "B"]

    def test_edit_recomputes_evidence(self, service, approved_brief):
        exp = generate(service, approved_brief)
        fid = approved_brief["feedback_ids"][3]
        text = f"Customers cannot chain automations {format_citation(fid, 'chain two automations together')}."
        updated = service.update_section(exp.experiment_id, "problem_statement", text, "pm")
        assert [r.feedback_id for r in updated.evidence_references if r.supports == "problem_statement"] == [fid]

    def test_unknown_component_rejected(self, service, approved_brief):
        exp = generate(service, approved_brief)
        with pytest.raises(ValueError):
            service.update_section(exp.experiment_id, "budget", "x", "pm")

    def test_missing_experiment(self, service):
        with pytest.raises(ExperimentNotFoundError):
            service.update_section(999, "primary_metric", "x", "pm")


class TestWorkflow:
    def test_draft_reviewed_approved_archived(self, service, approved_brief):
        exp = generate(service, approved_brief)
        service.transition(exp.experiment_id, "reviewed", "pm")
        approved = service.approve_experiment(exp.experiment_id, "pm")
        assert approved.status == "approved"
        archived = service.archive_experiment(exp.experiment_id, "pm")
        assert archived.status == "archived"
        history = [h["changes"]["status"]["new"] for h in archived.version_history if "status" in h["changes"]]
        assert history == ["reviewed", "approved", "archived"]

    def test_approve_requires_review(self, service, approved_brief):
        exp = generate(service, approved_brief)
        with pytest.raises(InvalidTransitionError):
            service.approve_experiment(exp.experiment_id, "pm")

    def test_approve_blocked_by_unsupported_claims(self, service, approved_brief):
        exp = generate(service, approved_brief, problem_statement="Customers hate automations.")
        service.transition(exp.experiment_id, "reviewed", "pm")
        with pytest.raises(ValidationError, match="evidence"):
            service.approve_experiment(exp.experiment_id, "pm")
        assert service.get_experiment(exp.experiment_id).status == "reviewed"

    def test_approved_is_read_only(self, service, approved_brief):
        exp = generate(service, approved_brief)
        service.transition(exp.experiment_id, "reviewed", "pm")
        service.approve_experiment(exp.experiment_id, "pm")
        with pytest.raises(InvalidTransitionError):
            service.update_section(exp.experiment_id, "primary_metric", "x", "pm")


class TestActualResults:
    def test_record_actual_results_on_approved(self, service, approved_brief):
        exp = generate(service, approved_brief)
        service.transition(exp.experiment_id, "reviewed", "pm")
        service.approve_experiment(exp.experiment_id, "pm")
        updated = service.record_actual_results(
            exp.experiment_id, {"Automation setup completion rate": "64% (control 48%)"}, "pm", notes="4-week test"
        )
        result = updated.actual_results[-1]
        assert result.metric == "Automation setup completion rate"
        assert result.value == "64% (control 48%)"
        assert result.recorded_by == "pm"
        assert "actual_results" in updated.version_history[-1]["changes"]

    def test_results_only_after_approval(self, service, approved_brief):
        exp = generate(service, approved_brief)
        with pytest.raises(InvalidTransitionError):
            service.record_actual_results(exp.experiment_id, {"x": "1"}, "pm")

    def test_empty_values_rejected(self, service, approved_brief):
        exp = generate(service, approved_brief)
        service.transition(exp.experiment_id, "reviewed", "pm")
        service.approve_experiment(exp.experiment_id, "pm")
        with pytest.raises(ValueError):
            service.record_actual_results(exp.experiment_id, {"x": "  "}, "pm")


class TestQueriesAndExport:
    def test_list_filters(self, service, approved_brief):
        exp = generate(service, approved_brief)
        pid = approved_brief["product_id"]
        assert [e.experiment_id for e in service.list_experiments(pid)] == [exp.experiment_id]
        assert service.list_experiments(pid, status="approved") == []
        assert [e.experiment_id for e in service.list_for_brief(approved_brief["brief_id"])] == [exp.experiment_id]

    def test_evidence_details_have_original_feedback(self, service, approved_brief):
        exp = generate(service, approved_brief)
        details = service.evidence_details(exp)
        assert all(d["feedback_text"] for d in details)
        assert all(d["quote"] in d["feedback_text"] for d in details)

    def test_markdown_export_labels_suggested_and_actual(self, service, approved_brief):
        exp = generate(service, approved_brief)
        service.transition(exp.experiment_id, "reviewed", "pm")
        service.approve_experiment(exp.experiment_id, "pm")
        exp = service.record_actual_results(exp.experiment_id, {"Automation setup completion rate": "64%"}, "pm")
        md = to_markdown(exp, service.evidence_details(exp))
        assert "# Experiment Hypothesis" in md
        assert "(suggested)" in md.lower()
        assert "Actual results" in md and "64%" in md
        assert "## Evidence" in md
