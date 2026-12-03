"""Models and errors for Opportunity Brief generation (PRD Feature 6)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from productsignal.evidence import FeedbackItem
from productsignal.scoring.models import ClusterFeedbackSummary

# PRD Feature 6 output structure, in order (mirrors saas.yaml opportunity_brief_sections).
BRIEF_SECTIONS: List[str] = [
    "problem_statement",
    "customer_impact",
    "evidence_summary",
    "affected_segments",
    "frequency_and_severity",
    "existing_limitations",
    "potential_opportunities",
    "risks_and_assumptions",
    "recommended_investigation",
    "suggested_next_steps",
]

SECTION_TITLES: Dict[str, str] = {
    "problem_statement": "Problem statement",
    "customer_impact": "Customer impact",
    "evidence_summary": "Evidence summary",
    "affected_segments": "Affected customer segments",
    "frequency_and_severity": "Frequency and severity",
    "existing_limitations": "Existing limitations",
    "potential_opportunities": "Potential product opportunities",
    "risks_and_assumptions": "Risks and assumptions",
    "recommended_investigation": "Recommended investigation",
    "suggested_next_steps": "Suggested next steps",
}

# Factual sections: every sentence must cite feedback or be labelled [ASSUMPTION].
EVIDENCE_REQUIRED_SECTIONS = {
    "problem_statement",
    "customer_impact",
    "evidence_summary",
    "existing_limitations",
}

# Computed from cluster statistics and scores, never by the LLM.
DETERMINISTIC_SECTIONS = {"affected_segments", "frequency_and_severity"}

BriefStatus = Literal["draft", "reviewed", "approved", "archived"]


class OpportunityBrief(BaseModel):
    brief_id: Optional[int] = None
    opportunity_id: int
    product_id: int
    status: BriefStatus = "draft"
    sections: Dict[str, str]
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generation_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class BriefContext:
    """Everything a brief is generated from."""

    opportunity: Dict[str, Any]
    cluster_title: str
    cluster_description: str
    product_name: str
    target_customers: str
    primary_use_case: str
    summary: ClusterFeedbackSummary
    feedback: List[FeedbackItem] = field(default_factory=list)

    @property
    def feedback_pool(self) -> Dict[int, str]:
        return {item.feedback_id: item.text for item in self.feedback}


class BriefError(Exception):
    """Base class for brief failures."""


class OpportunityNotFoundError(BriefError):
    pass


class BriefNotFoundError(BriefError):
    pass


class BriefGenerationError(BriefError):
    """The LLM call failed or returned an unusable document."""


class BriefValidationError(BriefError):
    """The brief fails the evidence guardrails required for approval."""
