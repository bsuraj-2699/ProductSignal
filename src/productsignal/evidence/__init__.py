"""
Evidence traceability shared by generated documents (opportunity briefs,
experiment hypotheses).

Generated text cites feedback inline as [FEEDBACK_ID: <id>: "<verbatim quote>"].
This package parses those citations, verifies each quote is a verbatim
substring of the cited feedback, checks that every factual sentence carries a
citation or an explicit [ASSUMPTION] label, and moves documents through the
shared draft → reviewed → approved → archived review workflow.
"""

from .citations import (
    ASSUMPTION_MARKER,
    Citation,
    find_unsupported_sentences,
    format_citation,
    parse_citations,
    split_claims,
    strip_citations,
    verify_citation,
)
from .repository import FeedbackItem, load_cluster_feedback
from .validation import SectionValidationResult, validate_sections
from .workflow import (
    EDITABLE_STATUSES,
    REVIEW_STATUSES,
    InvalidTransitionError,
    allowed_transitions,
    check_transition,
)

__all__ = [
    "ASSUMPTION_MARKER",
    "Citation",
    "find_unsupported_sentences",
    "format_citation",
    "parse_citations",
    "split_claims",
    "strip_citations",
    "verify_citation",
    "FeedbackItem",
    "load_cluster_feedback",
    "SectionValidationResult",
    "validate_sections",
    "EDITABLE_STATUSES",
    "REVIEW_STATUSES",
    "InvalidTransitionError",
    "allowed_transitions",
    "check_transition",
]
