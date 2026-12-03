"""Models and errors for Draft PRD generation (PRD V2 Feature 8)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from productsignal.evidence import FeedbackItem

# PRD V2 Feature 8 "Generated sections", in order.
PRD_SECTIONS: List[str] = [
    "problem_statement",
    "product_context",
    "user_personas",
    "goals_and_non_goals",
    "user_stories",
    "functional_requirements",
    "acceptance_criteria",
    "success_metrics",
    "risks_and_dependencies",
    "open_questions",
]

SECTION_TITLES: Dict[str, str] = {
    "problem_statement": "Problem statement",
    "product_context": "Product context",
    "user_personas": "User personas",
    "goals_and_non_goals": "Goals and non-goals",
    "user_stories": "User stories",
    "functional_requirements": "Functional requirements",
    "acceptance_criteria": "Acceptance criteria",
    "success_metrics": "Success metrics",
    "risks_and_dependencies": "Risks and dependencies",
    "open_questions": "Open questions",
}

# Factual claims about customers must cite feedback.
EVIDENCE_REQUIRED_SECTIONS = {"problem_statement"}

# Built from the saved product context (Feature 8: "must use the saved product context").
DETERMINISTIC_SECTIONS = {"product_context"}

PRDStatus = Literal["draft", "reviewed", "approved", "archived"]


class PRD(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    prd_id: Optional[int] = None
    opportunity_brief_id: int
    experiment_id: Optional[int] = None
    opportunity_id: int
    product_id: int
    status: PRDStatus = "draft"
    sections: Dict[str, str]
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)
    version_history: List[Dict[str, Any]] = Field(default_factory=list)
    generation_metadata: Dict[str, Any] = Field(default_factory=dict)
    generated_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class PRDContext:
    """Everything a PRD is generated from."""

    product: Any  # ProductContext
    brief: Any  # OpportunityBrief (approved)
    experiment: Optional[Any]  # Experiment (approved) or None
    opportunity: Dict[str, Any]
    cluster_title: str
    feedback: List[FeedbackItem] = field(default_factory=list)

    @property
    def feedback_pool(self) -> Dict[int, str]:
        return {item.feedback_id: item.text for item in self.feedback}


class PRDError(Exception):
    """Base class for PRD failures."""


class BriefNotApprovedError(PRDError):
    """Source brief (or linked hypothesis) is missing or not approved."""


class PRDNotFoundError(PRDError):
    pass


class PRDGenerationError(PRDError):
    """The LLM call failed or returned an unusable document."""


class PRDValidationError(PRDError):
    """Evidence guardrails block approval."""
