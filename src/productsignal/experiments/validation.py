"""Evidence validation pipeline for experiment hypotheses (FR-003..006, FR-018/019)."""

from typing import Dict, Optional

from productsignal.config import ProductVibe, load_vibe_config
from productsignal.evidence import validate_sections

from .models import COMPONENTS, EVIDENCE_REQUIRED_COMPONENTS, Experiment, ValidationResult


class ValidationPipeline:
    def __init__(self, vibe: Optional[ProductVibe] = None):
        self.vibe = vibe or load_vibe_config("saas")

    def validate(self, experiment: Experiment, feedback_pool: Dict[int, str]) -> ValidationResult:
        """
        Check completeness and evidence for a hypothesis.

        feedback_pool maps feedback_id → feedback_text for the source cluster;
        citations outside it, or with non-verbatim quotes, are unsupported.
        """
        return validate_sections(
            sections=experiment.component_values(),
            required_sections=COMPONENTS,
            evidence_required=EVIDENCE_REQUIRED_COMPONENTS,
            feedback_pool=feedback_pool,
            guardrails=self.vibe.evidence_guardrails,
        )
