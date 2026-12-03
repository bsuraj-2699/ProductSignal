"""
Tests for inline citation parsing, formatting, verification and claim checks.

Citation format: [FEEDBACK_ID: <id>: "<verbatim quote>"]
"""

import pytest

from productsignal.evidence.citations import (
    ASSUMPTION_MARKER,
    Citation,
    find_unsupported_sentences,
    format_citation,
    parse_citations,
    split_claims,
    strip_citations,
    verify_citation,
)


class TestFormatAndParse:
    def test_format_citation_canonical(self):
        assert format_citation(42, "too slow") == '[FEEDBACK_ID: 42: "too slow"]'

    def test_round_trip(self):
        text = f"Dashboards are slow {format_citation(7, 'takes forever to load')}."
        assert parse_citations(text) == [Citation(feedback_id=7, quote="takes forever to load")]

    def test_parse_multiple(self):
        text = (
            'Users churn [FEEDBACK_ID: 1: "I am cancelling"] and complain '
            '[FEEDBACK_ID: 22: "support never answers"].'
        )
        assert [c.feedback_id for c in parse_citations(text)] == [1, 22]

    def test_parse_tolerates_spacing_and_comma(self):
        text = '[FEEDBACK_ID:5, "export broke"] and [FEEDBACK_ID 6: "sso fails"]'
        assert parse_citations(text) == [
            Citation(feedback_id=5, quote="export broke"),
            Citation(feedback_id=6, quote="sso fails"),
        ]

    def test_quote_may_contain_inner_quotes(self):
        text = '[FEEDBACK_ID: 3: "the "Save" button does nothing"]'
        assert parse_citations(text)[0].quote == 'the "Save" button does nothing'

    def test_no_citations(self):
        assert parse_citations("plain text") == []
        assert parse_citations("") == []

    def test_strip_citations(self):
        text = 'Slow load [FEEDBACK_ID: 1: "slow"]. Next.'
        assert strip_citations(text) == "Slow load. Next."


class TestVerifyCitation:
    POOL = {1: "The dashboard takes forever to load when I have more than 50 projects."}

    def test_verbatim_substring_passes(self):
        assert verify_citation(Citation(1, "takes forever to load"), self.POOL) is None

    def test_whitespace_differences_tolerated(self):
        assert verify_citation(Citation(1, "takes  forever\nto load"), self.POOL) is None

    def test_paraphrase_rejected(self):
        reason = verify_citation(Citation(1, "loads very slowly"), self.POOL)
        assert reason and "verbatim" in reason

    def test_unknown_feedback_rejected(self):
        reason = verify_citation(Citation(99, "takes forever"), self.POOL)
        assert reason and "99" in reason

    def test_case_sensitive(self):
        assert verify_citation(Citation(1, "TAKES FOREVER"), self.POOL) is not None


class TestClaims:
    def test_split_keeps_trailing_citation_with_sentence(self):
        text = 'Users abandon setup. [FEEDBACK_ID: 1: "gave up"] Pricing is unclear.'
        claims = split_claims(text)
        assert len(claims) == 2
        assert "FEEDBACK_ID" in claims[0]

    def test_period_inside_quote_does_not_split(self):
        text = 'Setup is confusing [FEEDBACK_ID: 1: "I tried. Then I gave up."]. Second claim here.'
        claims = split_claims(text)
        assert len(claims) == 2

    def test_uncited_sentence_flagged(self):
        text = 'Setup is confusing [FEEDBACK_ID: 1: "confusing"]. Most users are enterprise customers.'
        assert find_unsupported_sentences(text) == ["Most users are enterprise customers."]

    def test_assumption_label_accepted(self):
        text = f"{ASSUMPTION_MARKER} Most users are enterprise customers."
        assert find_unsupported_sentences(text) == []

    def test_short_fragments_ignored(self):
        assert find_unsupported_sentences("Yes.") == []

    def test_empty_text(self):
        assert find_unsupported_sentences("") == []
