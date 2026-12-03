"""
Experiment Hypothesis generation (PRD Feature 7, spec 009).

Turns an approved opportunity brief into a testable hypothesis with verified
evidence references, a human review workflow, and recorded actual results.
"""

from .engine import ExperimentEngine
from .export import to_markdown
from .models import (
    COMPONENT_TITLES,
    COMPONENTS,
    EVIDENCE_REQUIRED_COMPONENTS,
    SUGGESTED_COMPONENTS,
    ActualResult,
    DatabaseError,
    EvidenceReference,
    Experiment,
    ExperimentComponent,
    ExperimentContext,
    ExperimentError,
    ExperimentGenerationRequest,
    ExperimentNotFoundError,
    ExportError,
    LLMProviderError,
    NoClassifiedFeedbackError,
    OpportunityBriefNotFoundError,
    OpportunityNotFoundError,
    ValidationError,
    ValidationResult,
    VersionSnapshot,
)
from .prompting import FEW_SHOT_EXAMPLES, build_experiment_prompt, format_citation
from .repository import ExperimentRepository
from .service import ExperimentService
from .validation import ValidationPipeline

__all__ = [
    "COMPONENT_TITLES",
    "COMPONENTS",
    "EVIDENCE_REQUIRED_COMPONENTS",
    "SUGGESTED_COMPONENTS",
    "ActualResult",
    "EvidenceReference",
    "Experiment",
    "ExperimentComponent",
    "ExperimentContext",
    "ExperimentGenerationRequest",
    "ValidationResult",
    "VersionSnapshot",
    "ExperimentError",
    "OpportunityNotFoundError",
    "OpportunityBriefNotFoundError",
    "NoClassifiedFeedbackError",
    "ExperimentNotFoundError",
    "ValidationError",
    "LLMProviderError",
    "DatabaseError",
    "ExportError",
    "ExperimentEngine",
    "ExperimentRepository",
    "ExperimentService",
    "ValidationPipeline",
    "build_experiment_prompt",
    "format_citation",
    "FEW_SHOT_EXAMPLES",
    "to_markdown",
]
