"""
Draft PRD service (PRD V2 Feature 8).

Generates an editable 10-section PRD from an APPROVED opportunity brief and
the saved product context, optionally informed by an approved experiment
hypothesis for the same brief. Uses the shared evidence checks and review
workflow (draft ⇄ reviewed → approved → archived). Editing effort — a PRD V2
§14 evaluation metric — is derived from the version history.
"""

import difflib
from pathlib import Path
from typing import Any, Dict, List, Optional

from productsignal.config import ProductVibe, load_vibe_config
from productsignal.evidence import (
    EDITABLE_STATUSES,
    InvalidTransitionError,
    SectionValidationResult,
    check_transition,
    load_cluster_feedback,
    validate_sections,
)
from productsignal.evidence.history import enrich_references, version_snapshot
from productsignal.llm import LLMProvider, LLMProviderError, LLMTimeoutError
from productsignal.llm.json_output import JSONOutputError, parse_json_object

from .models import (
    EVIDENCE_REQUIRED_SECTIONS,
    PRD,
    PRD_SECTIONS,
    BriefNotApprovedError,
    PRDContext,
    PRDGenerationError,
    PRDNotFoundError,
    PRDValidationError,
)
from .prompting import LLM_SECTIONS, PROMPT_VERSION, build_prd_prompt, build_product_context_section
from .repository import PRDRepository

GENERATION_TIMEOUT_SECONDS = 150.0


def _as_markdown(value: Any) -> str:
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
        return "\n".join(item if item.startswith(("-", "*")) else f"- {item}" for item in items)
    return str(value).strip() if value is not None else ""


class PRDService:
    def __init__(self, db_path: Optional[Path] = None, vibe: Optional[ProductVibe] = None):
        self._db_path = db_path
        self._vibe = vibe
        self.repository = PRDRepository(db_path)

    @property
    def vibe(self) -> ProductVibe:
        if self._vibe is None:
            self._vibe = load_vibe_config("saas")
        return self._vibe

    # ------------------------------------------------------------------ context

    def load_context(self, opportunity_brief_id: int, experiment_id: Optional[int] = None) -> PRDContext:
        from productsignal.briefs import BriefService
        from productsignal.db.connection import get_connection
        from productsignal.experiments import ExperimentService
        from productsignal.product_context.repository import ProductContextRepository
        from productsignal.scoring.repository import OpportunityRepository

        brief = BriefService(db_path=self._db_path, vibe=self._vibe).get(opportunity_brief_id)
        if brief is None or brief.status != "approved":
            state = "not found" if brief is None else brief.status
            raise BriefNotApprovedError(f"Brief {opportunity_brief_id} is {state}; a PRD needs an approved brief")

        experiment = None
        if experiment_id is not None:
            experiment = ExperimentService(db_path=self._db_path, vibe=self._vibe).get_experiment(experiment_id)
            if experiment is None or experiment.opportunity_brief_id != opportunity_brief_id:
                raise BriefNotApprovedError(f"Hypothesis {experiment_id} does not belong to brief {opportunity_brief_id}")
            if experiment.status != "approved":
                raise BriefNotApprovedError(f"Hypothesis {experiment_id} is {experiment.status}; only approved hypotheses can be linked")

        opportunity = OpportunityRepository(self._db_path).get_opportunity(brief.opportunity_id)
        if not opportunity:
            raise BriefNotApprovedError(f"Opportunity {brief.opportunity_id} no longer exists")
        product = ProductContextRepository(self._db_path).get_product(opportunity["product_id"])
        if product is None:
            raise BriefNotApprovedError(f"Product {opportunity['product_id']} not found")
        with get_connection(self._db_path) as conn:
            cluster = conn.execute(
                "SELECT problem_title FROM clusters WHERE cluster_id = ?", (opportunity["cluster_id"],)
            ).fetchone()
        return PRDContext(
            product=product,
            brief=brief,
            experiment=experiment,
            opportunity=opportunity,
            cluster_title=cluster["problem_title"] if cluster else "",
            feedback=load_cluster_feedback(opportunity["cluster_id"], self._db_path),
        )

    def _feedback_pool(self, prd: PRD) -> Dict[int, str]:
        from productsignal.scoring.repository import OpportunityRepository

        opportunity = OpportunityRepository(self._db_path).get_opportunity(prd.opportunity_id)
        if not opportunity:
            return {}
        return {f.feedback_id: f.text for f in load_cluster_feedback(opportunity["cluster_id"], self._db_path)}

    # --------------------------------------------------------------- generation

    def generate(
        self,
        opportunity_brief_id: int,
        provider: LLMProvider,
        experiment_id: Optional[int] = None,
        user: str = "product_manager",
        temperature: Optional[float] = None,
    ) -> PRD:
        context = self.load_context(opportunity_brief_id, experiment_id)
        temperature = self.vibe.classification.temperature if temperature is None else temperature
        system_prompt, user_prompt = build_prd_prompt(context)
        try:
            response = provider.generate(
                user_prompt, system_prompt=system_prompt, temperature=temperature,
                timeout_seconds=GENERATION_TIMEOUT_SECONDS,
            )
        except LLMTimeoutError as exc:
            raise PRDGenerationError(f"LLM request timed out: {exc}") from exc
        except LLMProviderError as exc:
            raise PRDGenerationError(f"LLM provider error: {exc}") from exc

        try:
            data = parse_json_object(response.text)
        except JSONOutputError as exc:
            raise PRDGenerationError(f"Unusable model output: {exc}") from exc
        sections = {name: _as_markdown(data.get(name)) for name in LLM_SECTIONS}
        missing = [name for name, text in sections.items() if not text]
        if missing:
            raise PRDGenerationError(f"Model output is missing sections: {', '.join(missing)}")
        sections["product_context"] = build_product_context_section(context.product)

        prd = PRD(
            opportunity_brief_id=opportunity_brief_id,
            experiment_id=experiment_id,
            opportunity_id=context.opportunity["opportunity_id"],
            product_id=context.opportunity["product_id"],
            sections={name: sections[name] for name in PRD_SECTIONS},
            generation_metadata={
                "provider": response.provider,
                "model": response.model,
                "prompt_version": PROMPT_VERSION,
                "temperature": temperature,
                "generated_by": user,
            },
            version_history=[version_snapshot(user, {"generated": True}, "draft")],
        )
        prd.evidence_references = self._validate(prd, context.feedback_pool).evidence_references
        prd.prd_id = self.repository.create(prd)
        return self._require(prd.prd_id)

    # ------------------------------------------------------------------ queries

    def get(self, prd_id: int) -> Optional[PRD]:
        return self.repository.get(prd_id)

    def _require(self, prd_id: int) -> PRD:
        prd = self.repository.get(prd_id)
        if prd is None:
            raise PRDNotFoundError(f"PRD {prd_id} not found")
        return prd

    def list_for_brief(self, brief_id: int) -> List[PRD]:
        return self.repository.list_for_brief(brief_id)

    def list_for_product(self, product_id: int, status: Optional[str] = None) -> List[PRD]:
        return self.repository.list_for_product(product_id, status)

    def evidence_details(self, prd: PRD) -> List[Dict[str, Any]]:
        return enrich_references(prd.evidence_references, self._db_path)

    def editing_effort(self, prd: PRD) -> Dict[str, Any]:
        """
        How much the generated draft was changed by people (PRD V2 §14
        "PRD editing effort"). Originals are the first recorded `old` value of
        each edited section; changed_ratio is 1 - similarity over the document.
        """
        originals: Dict[str, str] = {}
        edit_events = 0
        for snap in prd.version_history:
            for key, change in snap.get("changes", {}).items():
                if key in PRD_SECTIONS:
                    edit_events += 1
                    originals.setdefault(key, change.get("old", ""))
        original_doc = "\n".join(originals.get(s, prd.sections[s]) for s in PRD_SECTIONS)
        current_doc = "\n".join(prd.sections[s] for s in PRD_SECTIONS)
        similarity = difflib.SequenceMatcher(None, original_doc, current_doc, autojunk=False).ratio()
        return {
            "sections_edited": sum(1 for s, old in originals.items() if old != prd.sections[s]),
            "total_sections": len(PRD_SECTIONS),
            "edit_events": edit_events,
            "changed_ratio": round(1 - similarity, 3),
        }

    # --------------------------------------------------------------- validation

    def _validate(self, prd: PRD, pool: Dict[int, str]) -> SectionValidationResult:
        return validate_sections(
            sections=prd.sections,
            required_sections=PRD_SECTIONS,
            evidence_required=EVIDENCE_REQUIRED_SECTIONS,
            feedback_pool=pool,
            guardrails=self.vibe.evidence_guardrails,
        )

    def validate(self, prd: PRD) -> SectionValidationResult:
        return self._validate(prd, self._feedback_pool(prd))

    # ------------------------------------------------------------------- review

    def update_section(self, prd_id: int, section: str, content: str, user: str) -> PRD:
        if section not in PRD_SECTIONS:
            raise ValueError(f"Unknown PRD section {section!r}")
        prd = self._require(prd_id)
        if prd.status not in EDITABLE_STATUSES:
            raise InvalidTransitionError(f"A {prd.status} PRD cannot be edited")
        old = prd.sections[section]
        content = content.strip()
        if old == content:
            return prd
        sections = dict(prd.sections)
        sections[section] = content
        prd.sections = sections
        prd.evidence_references = self.validate(prd).evidence_references
        prd.version_history = [*prd.version_history, version_snapshot(user, {section: {"old": old, "new": content}}, prd.status)]
        self.repository.save(prd)
        return self._require(prd_id)

    def transition(self, prd_id: int, new_status: str, user: str) -> PRD:
        prd = self._require(prd_id)
        check_transition(prd.status, new_status)
        if new_status == "approved":
            result = self.validate(prd)
            if not result.is_valid:
                issues = len(result.unsupported_claims) + len(result.missing_sections)
                raise PRDValidationError(f"Cannot approve: {issues} evidence issue(s) must be fixed first")
        prd.version_history = [
            *prd.version_history,
            version_snapshot(user, {"status": {"old": prd.status, "new": new_status}}, new_status),
        ]
        prd.status = new_status
        self.repository.save(prd)
        return self._require(prd_id)
