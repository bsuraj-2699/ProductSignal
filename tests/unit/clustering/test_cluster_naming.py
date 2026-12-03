"""
Tests for LLM cluster naming output parsing.

Regression: gemini-3.5-flash-lite wraps JSON in a ```json fence, which made
json.loads fail with "Expecting value: line 1 column 1 (char 0)" and aborted
the whole clustering run.
"""

import json

import pytest

from productsignal.clustering.models import NamingError
from productsignal.clustering.naming import LLMClusterNamer
from productsignal.llm import FakeProvider

BODY = {"problem_title": "CSV Export Failures", "problem_description": "Exports fail or time out."}
SAMPLES = ["Export to CSV fails.", "CSV export times out."]


def name_with(sample_saas_vibe, text):
    return LLMClusterNamer(FakeProvider(responses=[text]), sample_saas_vibe).generate(SAMPLES)


def test_bare_json(sample_saas_vibe):
    result = name_with(sample_saas_vibe, json.dumps(BODY))
    assert result.problem_title == "CSV Export Failures"


@pytest.mark.parametrize("wrapper", ["```json\n{}\n```", "```\n{}\n```", "\n  ```json\n{}\n```  \n"])
def test_fenced_json_accepted(sample_saas_vibe, wrapper):
    result = name_with(sample_saas_vibe, wrapper.replace("{}", json.dumps(BODY, indent=2)))
    assert result.problem_description == "Exports fail or time out."


@pytest.mark.parametrize("text, match", [
    ("", "empty"),
    ("Here is the JSON: {}", "not valid JSON"),
    ('["a"]', "JSON object"),
    ('{"problem_title": "", "problem_description": "x"}', "problem_title"),
    ('{"problem_title": "T", "problem_description": null}', "problem_description"),
])
def test_unusable_output_raises_naming_error(sample_saas_vibe, text, match):
    with pytest.raises(NamingError, match=match):
        name_with(sample_saas_vibe, text)


def test_long_values_truncated(sample_saas_vibe):
    result = name_with(sample_saas_vibe, json.dumps({"problem_title": "T" * 120, "problem_description": "D" * 400}))
    assert len(result.problem_title) == 80 and len(result.problem_description) == 300
