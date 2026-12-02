"""
Experiment Hypothesis Generation package for ProductSignal.

Provides functionality for generating experiment hypotheses from approved
opportunity briefs with evidence traceability and validation.
"""

from .models import (
    Experiment,
    ExperimentComponent,
    EvidenceReference,
    ExperimentGenerationRequest,
    ValidationResult,
    VersionSnapshot,
    ExperimentError,
    OpportunityNotFoundError,
    OpportunityBriefNotFoundError,
    NoClassifiedFeedbackError,
    ValidationError,
    LLMProviderError,
    DatabaseError,
    ExportError,
)

from .engine import ExperimentEngine
from .repository import ExperimentRepository
from .service import ExperimentService
from .validation import ValidationPipeline
from .prompting import build_experiment_prompt, format_citation, FEW_SHOT_EXAMPLES

__all__ = [
    # Models
    "Experiment",
    "ExperimentComponent",
    "EvidenceReference",
    "ExperimentGenerationRequest",
    "ValidationResult",
    "VersionSnapshot",
    # Errors
    "ExperimentError",
    "OpportunityNotFoundError",
    "OpportunityBriefNotFoundError",
    "NoClassifiedFeedbackError",
    "ValidationError",
    "LLMProviderError",
    "DatabaseError",
    "ExportError",
    # Core components
    "ExperimentEngine",
    "ExperimentRepository",
    "ExperimentService",
    "ValidationPipeline",
    # Prompting
    "build_experiment_prompt",
    "format_citation",
    "FEW_SHOT_EXAMPLES",
]