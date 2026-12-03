"""
Inline citation handling.

Canonical citation: [FEEDBACK_ID: 42: "verbatim quote"]
Parsing is tolerant of small formatting slips LLMs make (missing colon,
comma separator, extra spaces) but quotes are always verified verbatim.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional

ASSUMPTION_MARKER = "[ASSUMPTION]"

# Non-greedy quote up to the closing `"]` so quotes may contain inner quotes.
CITATION_PATTERN = re.compile(
    r'\[FEEDBACK_ID[:\s]\s*(\d+)\s*[:,]?\s*"(.+?)"\s*\]',
    re.DOTALL,
)

_PLACEHOLDER = "⁣CITE⁣"
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_MIN_CLAIM_WORDS = 3


@dataclass(frozen=True)
class Citation:
    feedback_id: int
    quote: str


def format_citation(feedback_id: int, quote: str) -> str:
    """Render a citation in the canonical inline format."""
    return f'[FEEDBACK_ID: {feedback_id}: "{quote}"]'


def parse_citations(text: Optional[str]) -> List[Citation]:
    """Extract all citations from text, in order of appearance."""
    if not text:
        return []
    return [
        Citation(feedback_id=int(fid), quote=quote.strip())
        for fid, quote in CITATION_PATTERN.findall(text)
    ]


def strip_citations(text: str) -> str:
    """Remove citations, tidying the whitespace they leave behind."""
    stripped = CITATION_PATTERN.sub("", text or "")
    stripped = re.sub(r"\s+([.,;:!?])", r"\1", stripped)
    return re.sub(r"[ \t]{2,}", " ", stripped).strip()


def _normalize(text: str) -> str:
    return " ".join(text.split())


def verify_citation(citation: Citation, feedback_pool: Dict[int, str]) -> Optional[str]:
    """
    Check a citation against the allowed feedback.

    Returns None when valid, otherwise a human-readable reason.
    Whitespace differences are tolerated; wording and case are not.
    """
    source = feedback_pool.get(citation.feedback_id)
    if source is None:
        return f"Feedback {citation.feedback_id} is not part of the source evidence"
    if not citation.quote.strip():
        return f"Empty quote for feedback {citation.feedback_id}"
    if _normalize(citation.quote) not in _normalize(source):
        return (
            f"Quote is not verbatim from feedback {citation.feedback_id}: "
            f'"{citation.quote}"'
        )
    return None


def split_claims(text: Optional[str]) -> List[str]:
    """
    Split text into sentence-level claims.

    Citations are masked first so punctuation inside quotes cannot split a
    sentence, and a citation that follows the sentence's full stop stays
    attached to that sentence.
    """
    if not text or not text.strip():
        return []

    citations: List[str] = []

    def _mask(match: re.Match) -> str:
        citations.append(match.group(0))
        return f"{_PLACEHOLDER}{len(citations) - 1}{_PLACEHOLDER}"

    masked = CITATION_PATTERN.sub(_mask, text.strip())
    pieces = [p for p in _SENTENCE_BOUNDARY.split(masked) if p.strip()]

    merged: List[str] = []
    leading_citations = re.compile(rf"^(\s*{_PLACEHOLDER}\d+{_PLACEHOLDER}[\s.,;]*)+")
    for piece in pieces:
        lead = leading_citations.match(piece)
        if merged and lead:
            # Citation after the previous sentence's full stop belongs to it.
            merged[-1] = f"{merged[-1]} {lead.group(0).strip()}"
            piece = piece[lead.end():]
        if piece.strip():
            merged.append(piece.strip())

    def _unmask(s: str) -> str:
        return re.sub(
            rf"{_PLACEHOLDER}(\d+){_PLACEHOLDER}",
            lambda m: citations[int(m.group(1))],
            s,
        )

    return [_unmask(p) for p in merged]


def is_assumption(claim: str) -> bool:
    return ASSUMPTION_MARKER.lower() in claim.lower()


def is_trivial(claim: str) -> bool:
    return len(strip_citations(claim).replace(ASSUMPTION_MARKER, "").split()) < _MIN_CLAIM_WORDS


def find_unsupported_sentences(text: Optional[str]) -> List[str]:
    """Sentences that neither cite feedback nor are labelled [ASSUMPTION]."""
    return [
        claim
        for claim in split_claims(text)
        if not is_trivial(claim)
        and not is_assumption(claim)
        and not parse_citations(claim)
    ]
