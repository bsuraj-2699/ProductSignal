"""
Tests for Opportunity Brief generation and review (Feature 6).

Uses a real temporary SQLite database (seeded_db / scored_db fixtures) and the
deterministic FakeProvider, so no network access is needed.
"""

import json

import pytest

from productsignal.briefs import (
    BRIEF_SECTIONS,
    BriefGenerationError,
    BriefNotFoundError,
    BriefService,
    BriefValidationError,
    OpportunityNotFoundError,
)
from productsignal.briefs.prompting import LLM_SECTIONS, build_brief_prompt
from productsignal.evidence import InvalidTransitionError, format_citation
from productsignal.llm import FakeProvider


def llm_brief(fb_ids, fb_text, **overrides):
    """A well-formed LLM brief response citing real seeded feedback."""
    first, second = fb_ids[0], fb_ids[1]
    cite1 = format_citation(first, "Setting up automations is confusing")
    cite2 = format_citation(second, "three support tickets about automation triggers")
    body = {
        "problem_statement": f"Customers find automation setup confusing {cite1}.",
        "customer_impact": f"Some customers abandon setup entirely {format_citation(first, 'I gave up after an hour')}.",
        "evidence_summary": f"Reports span tickets and surveys {cite2}.",
        "existing_limitations": f"Documentation is outdated {format_citation(fb_ids[2], 'the docs are outdated')}.",
        "potential_opportunities": "Introduce a guided setup wizard.",
        "risks_and_assumptions": "[ASSUMPTION] A wizard may slow down expert users.",
        "recommended_investigation": "Interview five SMB admins who abandoned setup.",
        "suggested_next_steps": "Prototype the wizard and test with new accounts.",
    }
    body.update(overrides)
    return json.dumps(body)


@pytest.fixture
def service(scored_db):
    return BriefService(db_path=scored_db["db_path"])


def generate(service, db, **overrides):
    provider = FakeProvider(responses=[llm_brief(db["feedback_ids"], db["feedback_text"], **overrides)])
    return service.generate(db["opportunity_id"], provider), provider


class TestPrompt:
    def test_prompt_lists_feedback_with_ids_and_citation_rules(self, scored_db):
        service = BriefService(db_path=scored_db["db_path"])
        context = service.load_context(scored_db["opportunity_id"])
        system, user = build_brief_prompt(context)
        assert "[FEEDBACK_ID:" in system and "[ASSUMPTION]" in system
        for fid in scored_db["feedback_ids"]:
            assert f"FEEDBACK_ID {fid}" in user
        assert "Automation setup is confusing" in user
        for section in LLM_SECTIONS:
            assert section in user


class TestGenerate:
    def test_generates_all_ten_sections_as_draft(self, service, scored_db):
        brief, provider = generate(service, scored_db)
        assert brief.brief_id is not None
        assert brief.status == "draft"
        assert set(brief.sections) == set(BRIEF_SECTIONS)
        assert all(brief.sections[s].strip() for s in BRIEF_SECTIONS)
        assert provider.recorded_requests[0].temperature == pytest.approx(0.1)

    def test_deterministic_sections_come_from_cluster_data(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        assert "4 feedback" in brief.sections["frequency_and_severity"]
        assert "smb" in brief.sections["affected_segments"]

    def test_evidence_references_are_verified_and_stored(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        stored = service.get(brief.brief_id)
        ids = {ref["feedback_id"] for ref in stored.evidence_references}
        assert ids <= set(scored_db["feedback_ids"])
        assert {"feedback_id", "quote", "supports"} <= set(stored.evidence_references[0])

    def test_valid_brief_passes_validation(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        assert service.validate(brief).is_valid

    def test_fabricated_quote_is_stored_but_flagged(self, service, scored_db):
        fake = format_citation(scored_db["feedback_ids"][0], "I love this product")
        brief, _ = generate(service, scored_db, problem_statement=f"Setup is confusing {fake}.")
        result = service.validate(brief)
        assert not result.is_valid
        assert any("verbatim" in c["reason"] for c in result.unsupported_claims)

    def test_generation_metadata_recorded(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        assert brief.generation_metadata["provider"] == "fake"
        assert brief.generation_metadata["prompt_version"]

    def test_unknown_opportunity(self, service):
        with pytest.raises(OpportunityNotFoundError):
            service.generate(9999, FakeProvider(responses=["{}"]))

    def test_invalid_json_raises_and_stores_nothing(self, service, scored_db):
        with pytest.raises(BriefGenerationError, match="JSON"):
            service.generate(scored_db["opportunity_id"], FakeProvider(responses=["not json"]))
        assert service.list_for_opportunity(scored_db["opportunity_id"]) == []

    def test_missing_llm_section_raises(self, service, scored_db):
        data = json.loads(llm_brief(scored_db["feedback_ids"], scored_db["feedback_text"]))
        del data["customer_impact"]
        with pytest.raises(BriefGenerationError, match="customer_impact"):
            service.generate(scored_db["opportunity_id"], FakeProvider(responses=[json.dumps(data)]))

    def test_fenced_json_accepted(self, service, scored_db):
        body = llm_brief(scored_db["feedback_ids"], scored_db["feedback_text"])
        provider = FakeProvider(responses=[f"```json\n{body}\n```"])
        assert service.generate(scored_db["opportunity_id"], provider).brief_id

    def test_provider_failure_wrapped(self, service, scored_db):
        from productsignal.llm import LLMTimeoutError

        with pytest.raises(BriefGenerationError, match="timed out|LLM"):
            service.generate(scored_db["opportunity_id"], FakeProvider(responses=[LLMTimeoutError("slow")]))


class TestReview:
    def test_edit_section_records_history(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        updated = service.update_section(brief.brief_id, "potential_opportunities", "Ship templates.", "pm")
        assert updated.sections["potential_opportunities"] == "Ship templates."
        last = updated.version_history[-1]
        assert last["user"] == "pm"
        assert last["changes"]["potential_opportunities"]["new"] == "Ship templates."

    def test_edit_recomputes_evidence(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        fid = scored_db["feedback_ids"][3]
        text = f"Chaining automations is unclear {format_citation(fid, 'chain two automations together')}."
        updated = service.update_section(brief.brief_id, "existing_limitations", text, "pm")
        assert any(r["feedback_id"] == fid for r in updated.evidence_references)

    def test_unknown_section_rejected(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        with pytest.raises(ValueError):
            service.update_section(brief.brief_id, "nonsense", "x", "pm")

    def test_full_workflow_to_approved(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        service.transition(brief.brief_id, "reviewed", "pm")
        approved = service.transition(brief.brief_id, "approved", "pm")
        assert approved.status == "approved"
        statuses = [h["changes"]["status"]["new"] for h in approved.version_history if "status" in h["changes"]]
        assert statuses == ["reviewed", "approved"]

    def test_cannot_skip_review(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        with pytest.raises(InvalidTransitionError):
            service.transition(brief.brief_id, "approved", "pm")

    def test_cannot_approve_invalid_brief(self, service, scored_db):
        brief, _ = generate(service, scored_db, problem_statement="Customers are unhappy with automations.")
        service.transition(brief.brief_id, "reviewed", "pm")
        with pytest.raises(BriefValidationError, match="evidence"):
            service.transition(brief.brief_id, "approved", "pm")

    def test_approved_brief_is_read_only(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        service.transition(brief.brief_id, "reviewed", "pm")
        service.transition(brief.brief_id, "approved", "pm")
        with pytest.raises(InvalidTransitionError):
            service.update_section(brief.brief_id, "problem_statement", "x", "pm")

    def test_missing_brief(self, service):
        with pytest.raises(BriefNotFoundError):
            service.transition(424242, "reviewed", "pm")

    def test_list_for_product_filters_status(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        pid = scored_db["product_id"]
        assert [b.brief_id for b in service.list_for_product(pid)] == [brief.brief_id]
        assert service.list_for_product(pid, status="approved") == []

    def test_evidence_details_include_feedback_text(self, service, scored_db):
        brief, _ = generate(service, scored_db)
        details = service.evidence_details(brief)
        assert details and all(d["feedback_text"] for d in details)
