"""
Tests for batched classification (the path the AI Classification page uses).

Regressions:
- The batch prompt dropped the real system prompt (category descriptions and
  rules), so models invented categories such as "data_loss".
- One invalid item failed every item in its batch with the same error.
"""

import json

from productsignal.classification.service import (
    build_batch_classification_prompt,
    classify_feedback_batch,
)
from productsignal.llm import FakeProvider

ITEMS = [
    (1, "The dashboard takes forever to load with 50 projects."),
    (2, "I lost all my saved reports after the update."),
]


def item(category="performance_speed", quote="takes forever to load"):
    return {
        "primary_category": category,
        "secondary_category": None,
        "sentiment": "negative",
        "severity": "medium",
        "customer_intent": "report_issue",
        "summary": "Problem reported",
        "confidence": 0.9,
        "needs_review": False,
        "evidence_quotes": [{"quote": quote, "supports": "category"}],
        "classification_reasoning": "Stated in the feedback",
        "mentioned_feature": None,
        "is_actionable": True,
    }


def run(vibe, responses):
    provider = FakeProvider(responses=responses)
    result = classify_feedback_batch(ITEMS, 7, vibe, provider, parallel_workers=1)
    return result, provider


def test_batch_prompt_carries_vibe_taxonomy_and_rules(sample_saas_vibe):
    system, user = build_batch_classification_prompt(ITEMS, sample_saas_vibe)
    descriptions = sample_saas_vibe.classification_taxonomy.get("category_descriptions", {})
    for category in sample_saas_vibe.get_primary_categories():
        assert category in system
    if descriptions:
        assert next(iter(descriptions.values())) in system
    assert "EVIDENCE RULES" in system and "BATCH MODE" in system
    assert "exactly 2 objects" in user
    # Identical system prompt for every batch size, so the prompt cache can be reused.
    assert build_batch_classification_prompt(ITEMS[:1], sample_saas_vibe)[0] == system
    assert "AT MOST 2" in system and "ONE short sentence" in system
    assert "[FEEDBACK 1]" in user and "[FEEDBACK 2]" in user
    assert "lost all my saved reports" in user and "lost all my saved reports" not in system


def test_all_items_valid(sample_saas_vibe):
    batch = json.dumps([item(), item("data_accuracy", "lost all my saved reports")])
    result, provider = run(sample_saas_vibe, [batch])
    assert result.successful == 2 and result.failed == 0
    assert len(provider.recorded_requests) == 1
    assert {r.classification.prompt_version for r in result.results} == {"cls-v2-batch"}


def test_invented_category_only_fails_that_item_and_is_retried(sample_saas_vibe):
    batch = json.dumps([item(), item("data_loss", "lost all my saved reports")])
    retry = json.dumps(item("data_accuracy", "lost all my saved reports"))
    result, provider = run(sample_saas_vibe, [batch, retry])
    assert result.successful == 2 and result.errors == []
    by_id = {r.feedback_id: r.classification.primary_category for r in result.results}
    assert by_id == {1: "performance_speed", 2: "data_accuracy"}
    assert len(provider.recorded_requests) == 2


def test_item_failing_retry_is_reported_alone(sample_saas_vibe):
    batch = json.dumps([item(), item("data_loss", "lost all my saved reports")])
    retry = json.dumps(item("data_loss", "lost all my saved reports"))
    result, _ = run(sample_saas_vibe, [batch, retry])
    assert result.successful == 1 and result.failed == 1
    feedback_id, message = result.errors[0]
    assert feedback_id == 2 and "data_loss" in message


def test_unparseable_batch_falls_back_to_single_items(sample_saas_vibe):
    single_1 = json.dumps(item())
    single_2 = json.dumps(item("data_accuracy", "lost all my saved reports"))
    result, _ = run(sample_saas_vibe, ["not json", single_1, single_2])
    assert result.successful == 2 and result.failed == 0


# --- Phase 1/2: splitting, no stampede, dedup, progressive persistence -------

from productsignal.llm import LLMResponse, LLMResponseError, LLMTimeoutError  # noqa: E402

FOUR = [
    (11, "The dashboard takes forever to load with 50 projects."),
    (12, "I lost all my saved reports after the update."),
    (13, "Exports to CSV fail every time."),
    (14, "Please add dark mode."),
]
QUOTES = {11: "takes forever to load", 12: "lost all my saved reports", 13: "Exports to CSV fail", 14: "add dark mode"}


class Scripted:
    """Returns/raises scripted outcomes; records the feedback ids each request carried."""

    provider_name, model_name = "scripted", "m"

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def generate(self, prompt, **kwargs):
        self.requests.append([fid for fid, text in FOUR if text in prompt])
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if callable(outcome):
            outcome = outcome(self.requests[-1])
        return LLMResponse(text=outcome, provider="scripted", model="m")


def answer(ids):
    items = [item(quote=QUOTES[i]) for i in ids]
    return json.dumps(items if len(ids) > 1 else items[0])


def test_unusable_batch_is_split_in_halves_not_fired_item_by_item(sample_saas_vibe):
    provider = Scripted(["not json", answer, answer])
    result = classify_feedback_batch(FOUR, 7, sample_saas_vibe, provider, max_batch_size=4, parallel_workers=1)
    assert result.successful == 4 and result.failed == 0
    assert provider.requests == [[11, 12, 13, 14], [11, 12], [13, 14]]  # 3 requests, not 1 + 4


def test_timeout_is_split_too(sample_saas_vibe):
    provider = Scripted([LLMTimeoutError("slow"), answer, answer])
    result = classify_feedback_batch(FOUR, 7, sample_saas_vibe, provider, max_batch_size=4, parallel_workers=1)
    assert result.successful == 4


def test_http_error_after_retries_sends_no_more_requests(sample_saas_vibe):
    """Regression: a 503 batch was retried item by item, which caused 429s."""
    provider = Scripted([LLMResponseError("Gemini returned HTTP 503 (gave up after 5 attempts)", status_code=503)])
    result = classify_feedback_batch(FOUR, 7, sample_saas_vibe, provider, max_batch_size=4, parallel_workers=1)
    assert len(provider.requests) == 1
    assert result.failed == 4 and all("HTTP 503" in msg for _, msg in result.errors)


def test_duplicate_feedback_is_classified_once(sample_saas_vibe):
    items = FOUR[:2] + [(21, "  The dashboard takes forever to load with 50 projects. "), (22, FOUR[1][1])]
    provider = Scripted([answer])
    result = classify_feedback_batch(items, 7, sample_saas_vibe, provider, max_batch_size=10, parallel_workers=1)
    assert provider.requests == [[11, 12]]
    assert sorted(r.feedback_id for r in result.results) == [11, 12, 21, 22]
    copies = {r.feedback_id: r.classification.feedback_id for r in result.results}
    assert copies == {11: 11, 12: 12, 21: 21, 22: 22}


def test_on_batch_done_reports_each_batch_as_it_finishes(sample_saas_vibe):
    calls = []
    provider = Scripted([answer, answer])
    classify_feedback_batch(
        FOUR + [(15, "   ")], 7, sample_saas_vibe, provider, max_batch_size=2, parallel_workers=1,
        on_batch_done=lambda results, errors: calls.append(([r.feedback_id for r in results], [e[0] for e in errors])),
    )
    assert calls[0] == ([], [15])  # unusable feedback reported up front
    assert sorted(calls[1][0] + calls[2][0]) == [11, 12, 13, 14] and len(calls) == 3


def test_quota_exhausted_stops_the_run(sample_saas_vibe):
    """Once the API refuses for good, remaining batches are not sent."""
    from productsignal.llm import LLMQuotaExhaustedError

    provider = Scripted([LLMQuotaExhaustedError("HTTP 429: quota exhausted", status_code=429)])
    result = classify_feedback_batch(FOUR, 7, sample_saas_vibe, provider, max_batch_size=1, parallel_workers=1)
    assert len(provider.requests) == 1
    assert result.failed == 4
    assert all("quota exhausted" in msg for _, msg in result.errors)
    assert sum(msg.startswith("Not sent:") for _, msg in result.errors) == 3
