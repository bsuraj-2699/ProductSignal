"""Fixtures for experiment hypothesis tests: an approved brief to generate from."""

import json

import pytest

from productsignal.briefs import BriefService
from productsignal.evidence import format_citation
from productsignal.llm import FakeProvider


def brief_response(fb_ids):
    return json.dumps({
        "problem_statement": f"Automation setup is confusing {format_citation(fb_ids[0], 'Setting up automations is confusing')}.",
        "customer_impact": f"Customers abandon setup {format_citation(fb_ids[0], 'I gave up after an hour')}.",
        "evidence_summary": f"Tickets report broken triggers {format_citation(fb_ids[1], 'automation triggers not firing')}.",
        "existing_limitations": f"Docs are outdated {format_citation(fb_ids[2], 'the docs are outdated')}.",
        "potential_opportunities": "Guided setup wizard.",
        "risks_and_assumptions": "[ASSUMPTION] Experts may find a wizard slow.",
        "recommended_investigation": "Interview SMB admins.",
        "suggested_next_steps": "Prototype the wizard.",
    })


def hypothesis_response(fb_ids, **overrides):
    body = {
        "problem_statement": (
            "New customers struggle to configure automations "
            f"{format_citation(fb_ids[0], 'Setting up automations is confusing')}."
        ),
        "hypothesis_statement": (
            "If we introduce guided automation setup, more new customers will complete setup "
            f"{format_citation(fb_ids[2], 'needs a guided setup')}."
        ),
        "target_segment": "New SMB customers in their first 30 days",
        "primary_metric": "Automation setup completion rate",
        "secondary_metrics": ["Automation-related support tickets", "Time to first working automation"],
        "test_approach": "A/B test: 50% of new accounts get the guided setup for four weeks.",
        "guardrails": "Median setup time must not increase by more than 10%.",
    }
    body.update(overrides)
    return json.dumps(body)


@pytest.fixture
def approved_brief(scored_db):
    service = BriefService(db_path=scored_db["db_path"])
    brief = service.generate(
        scored_db["opportunity_id"], FakeProvider(responses=[brief_response(scored_db["feedback_ids"])])
    )
    service.transition(brief.brief_id, "reviewed", "pm")
    service.transition(brief.brief_id, "approved", "pm")
    return {**scored_db, "brief_id": brief.brief_id}


@pytest.fixture
def draft_brief(scored_db):
    service = BriefService(db_path=scored_db["db_path"])
    brief = service.generate(
        scored_db["opportunity_id"], FakeProvider(responses=[brief_response(scored_db["feedback_ids"])])
    )
    return {**scored_db, "brief_id": brief.brief_id}
