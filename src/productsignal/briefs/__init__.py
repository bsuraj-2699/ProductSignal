"""Opportunity Brief generation and review (PRD Feature 6)."""

from .models import (
    BRIEF_SECTIONS,
    DETERMINISTIC_SECTIONS,
    EVIDENCE_REQUIRED_SECTIONS,
    SECTION_TITLES,
    BriefError,
    BriefGenerationError,
    BriefNotFoundError,
    BriefValidationError,
    OpportunityBrief,
    OpportunityNotFoundError,
)
from .repository import BriefRepository
from .service import BriefService, list_opportunity_workspace

__all__ = [
    "BRIEF_SECTIONS",
    "DETERMINISTIC_SECTIONS",
    "EVIDENCE_REQUIRED_SECTIONS",
    "SECTION_TITLES",
    "BriefError",
    "BriefGenerationError",
    "BriefNotFoundError",
    "BriefValidationError",
    "OpportunityBrief",
    "OpportunityNotFoundError",
    "BriefRepository",
    "BriefService",
    "list_opportunity_workspace",
]
