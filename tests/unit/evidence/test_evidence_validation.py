"""Tests for section-level evidence validation shared by briefs and experiments."""

from productsignal.config import EvidenceGuardrails
from productsignal.evidence.validation import validate_sections

POOL = {
    1: "Setting up automations is confusing and I gave up after an hour.",
    2: "We opened three support tickets about automation triggers.",
}


def _validate(sections, required=("problem",), guardrails=None):
    return validate_sections(
        sections=sections,
        required_sections=["problem", "approach"],
        evidence_required=set(required),
        feedback_pool=POOL,
        guardrails=guardrails or EvidenceGuardrails(),
    )


def test_fully_supported_is_valid():
    result = _validate({
        "problem": 'Automation setup is confusing [FEEDBACK_ID: 1: "Setting up automations is confusing"].',
        "approach": "Run a controlled rollout of a guided wizard.",
    })
    assert result.is_valid
    assert result.evidence_coverage == 1.0
    assert result.unsupported_claims == []
    assert result.evidence_references == [
        {"feedback_id": 1, "quote": "Setting up automations is confusing", "supports": "problem"}
    ]


def test_missing_section():
    result = _validate({"problem": 'X is bad [FEEDBACK_ID: 1: "I gave up"].', "approach": "  "})
    assert not result.is_valid
    assert result.missing_sections == ["approach"]
    assert result.missing_components == ["approach"]  # alias used by experiments


def test_uncited_claim_in_required_section_fails():
    result = _validate({
        "problem": 'Setup is confusing [FEEDBACK_ID: 1: "I gave up"]. Enterprise users churn more.',
        "approach": "A/B test.",
    })
    assert not result.is_valid
    assert result.evidence_coverage == 0.5
    assert result.unsupported_claims[0]["section"] == "problem"
    assert result.unsupported_claims[0]["claim"] == "Enterprise users churn more."


def test_uncited_claim_in_optional_section_is_fine():
    result = _validate({
        "problem": 'Setup is confusing [FEEDBACK_ID: 1: "I gave up"].',
        "approach": "Ship a wizard to 20% of new accounts for four weeks.",
    })
    assert result.is_valid


def test_fabricated_quote_fails_even_in_optional_section():
    result = _validate({
        "problem": 'Setup is confusing [FEEDBACK_ID: 1: "I gave up"].',
        "approach": 'Customers want a wizard [FEEDBACK_ID: 2: "please add a wizard"].',
    })
    assert not result.is_valid
    assert result.unsupported_claims[0]["section"] == "approach"
    assert "verbatim" in result.unsupported_claims[0]["reason"]


def test_assumptions_counted():
    result = _validate({
        "problem": '[ASSUMPTION] Churn may rise. Setup is confusing [FEEDBACK_ID: 1: "I gave up"].',
        "approach": "A/B test.",
    })
    assert result.is_valid
    assert result.assumption_count == 1
    assert result.fact_assumption_ratio == 1.0


def test_no_evidence_at_all_fails_when_required():
    result = _validate({"problem": "[ASSUMPTION] Users might be confused.", "approach": "A/B test."})
    assert not result.is_valid
    assert any(c["reason"].startswith("No evidence") for c in result.unsupported_claims)


def test_guardrail_tolerance_respected():
    lenient = EvidenceGuardrails(max_claims_without_evidence=1)
    result = _validate(
        {
            "problem": 'Setup is confusing [FEEDBACK_ID: 1: "I gave up"]. Enterprise users churn more.',
            "approach": "A/B test.",
        },
        guardrails=lenient,
    )
    assert result.is_valid
    assert len(result.unsupported_claims) == 1  # still reported, just tolerated
