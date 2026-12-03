"""
Experiment hypothesis service (PRD Feature 7, spec 009).

Generates a hypothesis from an APPROVED opportunity brief (FR-001, FR-016),
verifies evidence against the brief's cluster, and runs the review workflow:
draft ⇄ reviewed → approved → archived. Drafts that fail validation are kept
for human correction; approval requires validation to pass (FR-018/019).
Actual measured results can be recorded once approved (FR-023) and are kept
separate from the suggested experiment design (FR-007/024).
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

from productsignal.config import ProductVibe, load_vibe_config
from productsignal.evidence import (
    EDITABLE_STATUSES,
    InvalidTransitionError,
    check_transition,
    load_cluster_feedback,
)
from productsignal.evidence.history import enrich_references, utc_now_iso, version_snapshot
from productsignal.llm import LLMProvider

from .engine import ExperimentEngine
from .models import (
    COMPONENTS,
    ActualResult,
    Experiment,
    ExperimentContext,
    ExperimentNotFoundError,
    NoClassifiedFeedbackError,
    OpportunityBriefNotFoundError,
    OpportunityNotFoundError,
    ValidationError,
    ValidationResult,
)
from .prompting import build_experiment_prompt
from .repository import ExperimentRepository
from .validation import ValidationPipeline


class ExperimentService:
    def __init__(self, db_path: Optional[Path] = None, vibe: Optional[ProductVibe] = None):
        self._db_path = db_path
        self._vibe = vibe
        self.repository = ExperimentRepository(db_path)

    @property
    def vibe(self) -> ProductVibe:
        if self._vibe is None:
            self._vibe = load_vibe_config("saas")
        return self._vibe

    # ------------------------------------------------------------------ context

    def _brief_service(self):
        from productsignal.briefs import BriefService

        return BriefService(db_path=self._db_path, vibe=self._vibe)

    def load_context(self, opportunity_brief_id: int) -> ExperimentContext:
        brief = self._brief_service().get(opportunity_brief_id)
        if brief is None:
            raise OpportunityBriefNotFoundError(f"Opportunity brief {opportunity_brief_id} not found")
        if brief.status != "approved":
            raise OpportunityBriefNotFoundError(
                f"Brief {opportunity_brief_id} is {brief.status}; only approved briefs can be used"
            )

        from productsignal.db.connection import get_connection
        from productsignal.product_context.repository import ProductContextRepository
        from productsignal.scoring.repository import OpportunityRepository

        opportunity = OpportunityRepository(self._db_path).get_opportunity(brief.opportunity_id)
        if not opportunity:
            raise OpportunityNotFoundError(f"Opportunity {brief.opportunity_id} not found")
        feedback = load_cluster_feedback(opportunity["cluster_id"], self._db_path)
        if not feedback:
            raise NoClassifiedFeedbackError(f"Cluster {opportunity['cluster_id']} has no feedback")
        with get_connection(self._db_path) as conn:
            cluster = conn.execute(
                "SELECT problem_title FROM clusters WHERE cluster_id = ?", (opportunity["cluster_id"],)
            ).fetchone()
        product = ProductContextRepository(self._db_path).get_product(opportunity["product_id"])
        return ExperimentContext(
            brief=brief,
            opportunity=opportunity,
            cluster_title=cluster["problem_title"] if cluster else "",
            product_name=product.name if product else "",
            target_customers=(product.target_customers if product else "") or "",
            feedback=feedback,
        )

    def feedback_pool(self, experiment: Experiment) -> Dict[int, str]:
        from productsignal.scoring.repository import OpportunityRepository

        opportunity = OpportunityRepository(self._db_path).get_opportunity(experiment.opportunity_id)
        if not opportunity:
            return {}
        return {f.feedback_id: f.text for f in load_cluster_feedback(opportunity["cluster_id"], self._db_path)}

    # --------------------------------------------------------------- generation

    def generate_and_store(
        self,
        opportunity_brief_id: int,
        provider: LLMProvider,
        user: str = "product_manager",
        temperature: Optional[float] = None,
    ) -> Experiment:
        context = self.load_context(opportunity_brief_id)
        temperature = self.vibe.classification.temperature if temperature is None else temperature
        system_prompt, user_prompt = build_experiment_prompt(context)
        components, metadata = ExperimentEngine(provider).generate(system_prompt, user_prompt, temperature)

        experiment = Experiment(
            opportunity_id=context.opportunity["opportunity_id"],
            opportunity_brief_id=opportunity_brief_id,
            product_id=context.opportunity["product_id"],
            status="draft",
            generation_metadata={**metadata, "generated_by": user},
            version_history=[version_snapshot(user, {"generated": True}, "draft")],
            **components,
        )
        experiment.evidence_references = self._validate(experiment, context.feedback_pool).evidence_references
        experiment.experiment_id = self.repository.create(experiment)
        return self._require(experiment.experiment_id)

    # ------------------------------------------------------------------ queries

    def get_experiment(self, experiment_id: int) -> Optional[Experiment]:
        return self.repository.get(experiment_id)

    def _require(self, experiment_id: int) -> Experiment:
        experiment = self.repository.get(experiment_id)
        if experiment is None:
            raise ExperimentNotFoundError(f"Experiment {experiment_id} not found")
        return experiment

    def list_experiments(self, product_id: int, status: Optional[str] = None) -> List[Experiment]:
        return self.repository.list_by_product(product_id, status)

    def list_for_brief(self, opportunity_brief_id: int) -> List[Experiment]:
        return self.repository.get_by_brief(opportunity_brief_id)

    def evidence_details(self, experiment: Experiment) -> List[Dict[str, Any]]:
        return enrich_references([r.model_dump() for r in experiment.evidence_references], self._db_path)

    @staticmethod
    def user_defined_components(experiment: Experiment) -> Set[str]:
        """Components a person has edited since generation (US2: user-defined vs AI-suggested)."""
        return {
            key
            for snap in experiment.version_history
            for key in snap.get("changes", {})
            if key in COMPONENTS
        }

    # --------------------------------------------------------------- validation

    def _validate(self, experiment: Experiment, pool: Dict[int, str]) -> ValidationResult:
        return ValidationPipeline(self.vibe).validate(experiment, pool)

    def validate(self, experiment: Experiment) -> ValidationResult:
        return self._validate(experiment, self.feedback_pool(experiment))

    # ------------------------------------------------------------------- review

    def update_section(
        self, experiment_id: int, component: str, new_content: Union[str, List[str]], user: str
    ) -> Experiment:
        if component not in COMPONENTS:
            raise ValueError(f"Unknown hypothesis component {component!r}")
        experiment = self._require(experiment_id)
        if experiment.status not in EDITABLE_STATUSES:
            raise InvalidTransitionError(f"A {experiment.status} hypothesis cannot be edited")

        if component == "secondary_metrics":
            lines = new_content.splitlines() if isinstance(new_content, str) else new_content
            value: Any = [line.strip() for line in lines if line.strip()]
        else:
            value = str(new_content).strip()

        old = getattr(experiment, component)
        if old == value:
            return experiment
        setattr(experiment, component, value)
        experiment.evidence_references = self.validate(experiment).evidence_references
        experiment.version_history.append(
            version_snapshot(user, {component: {"old": old, "new": value}}, experiment.status)
        )
        self.repository.update(experiment)
        return self._require(experiment_id)

    def transition(self, experiment_id: int, new_status: str, user: str) -> Experiment:
        experiment = self._require(experiment_id)
        check_transition(experiment.status, new_status)
        if new_status == "approved":
            result = self.validate(experiment)
            if not result.is_valid:
                issues = len(result.unsupported_claims) + len(result.missing_components)
                raise ValidationError(f"Cannot approve: {issues} evidence issue(s) must be fixed first")
        experiment.version_history.append(
            version_snapshot(user, {"status": {"old": experiment.status, "new": new_status}}, new_status)
        )
        experiment.status = new_status
        self.repository.update(experiment)
        return self._require(experiment_id)

    def approve_experiment(self, experiment_id: int, user: str) -> Experiment:
        return self.transition(experiment_id, "approved", user)

    def archive_experiment(self, experiment_id: int, user: str) -> Experiment:
        return self.transition(experiment_id, "archived", user)

    # ----------------------------------------------------------- actual results

    def record_actual_results(
        self,
        experiment_id: int,
        actual_metrics: Dict[str, str],
        user: str,
        notes: Optional[str] = None,
    ) -> Experiment:
        experiment = self._require(experiment_id)
        if experiment.status != "approved":
            raise InvalidTransitionError("Actual results can only be recorded for an approved hypothesis")
        cleaned = {m.strip(): str(v).strip() for m, v in actual_metrics.items() if m.strip()}
        if not cleaned or any(not v for v in cleaned.values()):
            raise ValueError("Every recorded metric needs a non-empty value")

        recorded_at = utc_now_iso()
        new_results = [
            ActualResult(metric=m, value=v, notes=notes or None, recorded_at=recorded_at, recorded_by=user)
            for m, v in cleaned.items()
        ]
        experiment.actual_results.extend(new_results)
        experiment.version_history.append(
            version_snapshot(user, {"actual_results": [r.model_dump() for r in new_results]}, experiment.status)
        )
        self.repository.update(experiment)
        return self._require(experiment_id)
