"""Prompting, engine parsing and validation for experiment hypotheses."""

import json

import pytest

from productsignal.evidence import format_citation
from productsignal.experiments import (
    ExperimentEngine,
    ExperimentService,
    LLMProviderError,
    ValidationError,
    ValidationPipeline,
    build_experiment_prompt,
)
from productsignal.llm import FakeProvider, LLMConnectionError

from .conftest import hypothesis_response


@pytest.fixture
def context(approved_brief):
    return ExperimentService(db_path=approved_brief["db_path"]).load_context(approved_brief["brief_id"])


class TestPrompt:
    def test_prompt_contains_brief_feedback_and_scores(self, context, approved_brief):
        system, user = build_experiment_prompt(context)
        assert "[FEEDBACK_ID:" in system and "[ASSUMPTION]" in system
        assert "Automation setup is confusing" in user  # brief problem statement
        for fid in approved_brief["feedback_ids"]:
            assert f"FEEDBACK_ID {fid}" in user
        assert "Opportunity score" in user
        for key in ("hypothesis_statement", "secondary_metrics", "guardrails"):
            assert key in user

    def test_prompt_says_metrics_are_suggestions(self, context):
        system, _ = build_experiment_prompt(context)
        assert "suggest" in system.lower()


class TestEngine:
    def test_parses_components(self, approved_brief):
        provider = FakeProvider(responses=[hypothesis_response(approved_brief["feedback_ids"])])
        components, meta = ExperimentEngine(provider).generate("sys", "user", temperature=0.1)
        assert components["secondary_metrics"] == [
            "Automation-related support tickets", "Time to first working automation"
        ]
        assert meta["provider"] == "fake"

    def test_secondary_metrics_string_is_split(self, approved_brief):
        provider = FakeProvider(responses=[hypothesis_response(
            approved_brief["feedback_ids"], secondary_metrics="Tickets\nTime to value"
        )])
        components, _ = ExperimentEngine(provider).generate("s", "u", temperature=0.1)
        assert components["secondary_metrics"] == ["Tickets", "Time to value"]

    def test_missing_component_rejected(self):
        body = json.loads(hypothesis_response([1, 2, 3]))
        del body["guardrails"]
        with pytest.raises(ValidationError, match="guardrails"):
            ExperimentEngine(FakeProvider(responses=[json.dumps(body)])).generate("s", "u", temperature=0.1)

    def test_malformed_json_rejected(self):
        with pytest.raises(ValidationError, match="JSON"):
            ExperimentEngine(FakeProvider(responses=["{oops"])).generate("s", "u", temperature=0.1)

    def test_provider_error_wrapped(self):
        engine = ExperimentEngine(FakeProvider(responses=[LLMConnectionError("down")]))
        with pytest.raises(LLMProviderError, match="down"):
            engine.generate("s", "u", temperature=0.1)

    def test_passes_temperature_and_timeout(self):
        provider = FakeProvider(responses=[hypothesis_response([1, 2, 3])])
        ExperimentEngine(provider).generate("sys", "usr", temperature=0.3)
        request = provider.recorded_requests[0]
        assert request.temperature == 0.3
        assert request.system_prompt == "sys"
        assert request.timeout_seconds and request.timeout_seconds >= 60


class TestValidationPipeline:
    def _experiment(self, approved_brief, **overrides):
        service = ExperimentService(db_path=approved_brief["db_path"])
        provider = FakeProvider(responses=[hypothesis_response(approved_brief["feedback_ids"], **overrides)])
        return service, service.generate_and_store(approved_brief["brief_id"], provider)

    def test_pipeline_can_be_constructed(self, sample_saas_vibe):
        """Regression: ValidationPipeline() raised NameError (_ValidationLogic)."""
        assert ValidationPipeline(sample_saas_vibe)

    def test_valid_hypothesis(self, approved_brief):
        service, exp = self._experiment(approved_brief)
        result = service.validate(exp)
        assert result.is_valid, result.unsupported_claims
        assert result.evidence_coverage == 1.0
        assert result.missing_components == []

    def test_uncited_problem_statement_flagged(self, approved_brief):
        service, exp = self._experiment(approved_brief, problem_statement="Customers hate automations.")
        result = service.validate(exp)
        assert not result.is_valid
        assert result.unsupported_claims[0]["section"] == "problem_statement"

    def test_suggested_components_need_no_citation(self, approved_brief):
        service, exp = self._experiment(approved_brief, test_approach="Run a controlled rollout to 20% of accounts.")
        assert service.validate(exp).is_valid

    def test_citation_outside_cluster_flagged(self, approved_brief):
        bad = format_citation(999999, "Setting up automations is confusing")
        service, exp = self._experiment(approved_brief, problem_statement=f"Setup is confusing {bad}.")
        result = service.validate(exp)
        assert not result.is_valid
        assert "999999" in result.unsupported_claims[0]["reason"]

    def test_assumption_labelled_hypothesis_still_needs_evidence_somewhere(self, approved_brief):
        service, exp = self._experiment(
            approved_brief,
            problem_statement="[ASSUMPTION] Setup is hard for new users.",
            hypothesis_statement="[ASSUMPTION] A wizard will help.",
        )
        assert not service.validate(exp).is_valid
