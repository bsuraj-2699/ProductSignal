"""
Review workflow shared by opportunity briefs and experiment hypotheses.

    draft ⇄ reviewed → approved → archived   (any status → archived)

Content is editable only while draft or reviewed. Approval additionally
requires a passing evidence validation, enforced by the owning service.
"""

from typing import Dict, FrozenSet

REVIEW_STATUSES = ("draft", "reviewed", "approved", "archived")
EDITABLE_STATUSES: FrozenSet[str] = frozenset({"draft", "reviewed"})

_TRANSITIONS: Dict[str, FrozenSet[str]] = {
    "draft": frozenset({"reviewed", "archived"}),
    "reviewed": frozenset({"draft", "approved", "archived"}),
    "approved": frozenset({"archived"}),
    "archived": frozenset(),
}


class InvalidTransitionError(ValueError):
    """Raised for a status change the review workflow does not allow."""


def allowed_transitions(status: str) -> FrozenSet[str]:
    return _TRANSITIONS.get(status, frozenset())


def check_transition(current: str, new: str) -> None:
    if new not in REVIEW_STATUSES:
        raise InvalidTransitionError(f"Unknown status {new!r}; expected one of {REVIEW_STATUSES}")
    if new not in allowed_transitions(current):
        raise InvalidTransitionError(f"Cannot move from {current!r} to {new!r}")
