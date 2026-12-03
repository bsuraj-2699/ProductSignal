"""Model-level tests for experiment hypotheses (spec 009 data model)."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from productsignal.experiments import (
    COMPONENTS,
    EVIDENCE_REQUIRED_COMPONENTS,
    SUGGESTED_COMPONENTS,
    EvidenceReference,
    Experiment,
    ExperimentError,
    ExperimentGenerationRequest,
    OpportunityBriefNotFoundError,
    ValidationError,
)


def make(**overrides):
    data = dict(
        opportunity_id=1, opportunity_brief_id=1, product_id=1,
        problem_statement="p", hypothesis_statement="h", target_segment="t",
        primary_metric="m", secondary_metrics=["s1"], test_approach="a", guardrails="g",
    )
    data.update(overrides)
    return Experiment(**data)


def test_components_match_vibe_template(sample_saas_vibe):
    assert COMPONENTS == sample_saas_vibe.experiment_hypothesis_template


def test_component_groups_partition_template():
    assert EVIDENCE_REQUIRED_COMPONENTS | SUGGESTED_COMPONENTS == set(COMPONENTS)
    assert not EVIDENCE_REQUIRED_COMPONENTS & SUGGESTED_COMPONENTS


def test_default_status_is_draft():
    assert make().status == "draft"


def test_invalid_status_rejected():
    with pytest.raises(PydanticValidationError):
        make(status="running")


def test_get_components_joins_secondary_metrics():
    exp = make(secondary_metrics=["a", "b"])
    assert exp.get_components()["secondary_metrics"] == "a\nb"
    assert list(exp.get_components()) == COMPONENTS


def test_evidence_reference_rejects_empty_quote():
    with pytest.raises(PydanticValidationError):
        EvidenceReference(feedback_id=1, quote="  ", supports="problem_statement")


def test_evidence_reference_rejects_unknown_component():
    with pytest.raises(PydanticValidationError):
        EvidenceReference(feedback_id=1, quote="x", supports="category")


def test_generation_request_temperature_bounds():
    assert ExperimentGenerationRequest(opportunity_brief_id=1).temperature == 0.1
    with pytest.raises(PydanticValidationError):
        ExperimentGenerationRequest(opportunity_brief_id=1, temperature=3.0)


def test_errors_share_base_class():
    assert issubclass(OpportunityBriefNotFoundError, ExperimentError)
    assert issubclass(ValidationError, ExperimentError)


def test_duplicate_class_definitions_removed():
    """Regression: models.py defined several classes 3-4 times, the last copy winning."""
    assert hasattr(Experiment, "get_components")
