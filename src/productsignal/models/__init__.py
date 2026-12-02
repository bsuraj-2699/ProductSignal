"""
Data models for ProductSignal.
"""

from .feedback import FeedbackRecord, FeedbackCreate
from .classification import Classification, ClassificationCreate
from .opportunity import Opportunity, OpportunityEvidence, OpportunityCreate, OpportunityUpdate, OpportunityEvidenceCreate, OpportunityEvidence

__all__ = [
    "FeedbackRecord",
    "FeedbackCreate",
    "Classification",
    "ClassificationCreate",
    "Opportunity",
    "OpportunityEvidence",
    "OpportunityCreate",
    "OpportunityUpdate",
    "OpportunityEvidenceCreate",
    "OpportunityEvidence",
]