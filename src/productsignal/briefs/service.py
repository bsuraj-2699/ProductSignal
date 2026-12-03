"""
Opportunity Brief service (PRD Feature 6).

Generates a 10-section brief for a scored opportunity, keeps evidence
references verified against the opportunity's cluster, and runs the
draft → reviewed → approved review workflow. Generated drafts are stored even
when they fail evidence validation, so a person can fix them; approval is
blocked until validation passes.
"""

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
from productsignal.evidence.history import enrich_references, utc_now_iso, version_snapshot
from productsignal.llm import LLMProvider, LLMProviderError, LLMTimeoutError
from productsignal.llm.json_output import JSONOutputError, parse_json_object
from productsignal.product_context.repository import ProductContextRepository
from productsignal.scoring.repository import ClusterScoringRepository, OpportunityRepository

from .models import (
    BRIEF_SECTIONS,
    EVIDENCE_REQUIRED_SECTIONS,
    BriefContext,
    BriefGenerationError,
    BriefNotFoundError,
    BriefValidationError,
    OpportunityBrief,
    OpportunityNotFoundError,
)
from .prompting import LLM_SECTIONS, PROMPT_VERSION, build_brief_prompt, build_deterministic_sections
from .repository import BriefRepository

GENERATION_TIMEOUT_SECONDS = 120.0


class BriefService:
    def __init__(self, db_path: Optional[Path] = None, vibe: Optional[ProductVibe] = None):
        self._db_path = db_path
        self._vibe = vibe
        self.repository = BriefRepository(db_path)

    @property
    def vibe(self) -> ProductVibe:
        if self._vibe is None:
            self._vibe = load_vibe_config("saas")
        return self._vibe

    # ------------------------------------------------------------------ context

    def load_context(self, opportunity_id: int) -> BriefContext:
        opportunity = OpportunityRepository(self._db_path).get_opportunity(opportunity_id)
        if not opportunity:
            raise OpportunityNotFoundError(f"Opportunity {opportunity_id} not found")
        cluster_id = opportunity["cluster_id"]
        summary = ClusterScoringRepository(self._db_path).get_cluster_feedback_summary(cluster_id)
        feedback = load_cluster_feedback(cluster_id, self._db_path)
        if summary is None or not feedback:
            raise BriefGenerationError(f"Cluster {cluster_id} has no feedback to build a brief from")

        from productsignal.db.connection import get_connection

        with get_connection(self._db_path) as conn:
            cluster = conn.execute(
                "SELECT problem_title, problem_description FROM clusters WHERE cluster_id = ?",
                (cluster_id,),
            ).fetchone()
        product = ProductContextRepository(self._db_path).get_product(opportunity["product_id"])

        return BriefContext(
            opportunity=opportunity,
            cluster_title=cluster["problem_title"] if cluster else f"Cluster {cluster_id}",
            cluster_description=(cluster["problem_description"] if cluster else "") or "",
            product_name=product.name if product else "",
            target_customers=(product.target_customers if product else "") or "",
            primary_use_case=(product.primary_use_case if product else "") or "",
            summary=summary,
            feedback=feedback,
        )

    def feedback_pool(self, opportunity_id: int) -> Dict[int, str]:
        opportunity = OpportunityRepository(self._db_path).get_opportunity(opportunity_id)
        if not opportunity:
            return {}
        return {f.feedback_id: f.text for f in load_cluster_feedback(opportunity["cluster_id"], self._db_path)}

    # --------------------------------------------------------------- generation

    def generate(
        self,
        opportunity_id: int,
        provider: LLMProvider,
        user: str = "product_manager",
        temperature: Optional[float] = None,
    ) -> OpportunityBrief:
        context = self.load_context(opportunity_id)
        system_prompt, user_prompt = build_brief_prompt(context)
        temperature = self.vibe.classification.temperature if temperature is None else temperature

        try:
            response = provider.generate(
                user_prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                timeout_seconds=GENERATION_TIMEOUT_SECONDS,
            )
        except LLMTimeoutError as exc:
            raise BriefGenerationError(f"LLM request timed out: {exc}") from exc
        except LLMProviderError as exc:
            raise BriefGenerationError(f"LLM provider error: {exc}") from exc

        try:
            data = parse_json_object(response.text)
        except JSONOutputError as exc:
            raise BriefGenerationError(f"Unusable model output: {exc}") from exc

        missing = [s for s in LLM_SECTIONS if not isinstance(data.get(s), str) or not data[s].strip()]
        if missing:
            raise BriefGenerationError(f"Model output is missing sections: {', '.join(missing)}")

        sections = {name: data[name].strip() for name in LLM_SECTIONS}
        sections.update(build_deterministic_sections(context))

        brief = OpportunityBrief(
            opportunity_id=opportunity_id,
            product_id=context.opportunity["product_id"],
            status="draft",
            sections={name: sections[name] for name in BRIEF_SECTIONS},
            generation_metadata={
                "provider": response.provider,
                "model": response.model,
                "prompt_version": PROMPT_VERSION,
                "temperature": temperature,
                "generated_by": user,
            },
        )
        brief.evidence_references = self._validate(brief, context.feedback_pool).evidence_references
        brief.version_history = [version_snapshot(user, {"generated": True}, "draft")]
        brief.brief_id = self.repository.create(brief)
        return self.get(brief.brief_id)

    # ------------------------------------------------------------------ queries

    def get(self, brief_id: int) -> Optional[OpportunityBrief]:
        return self.repository.get(brief_id)

    def _require(self, brief_id: int) -> OpportunityBrief:
        brief = self.repository.get(brief_id)
        if brief is None:
            raise BriefNotFoundError(f"Brief {brief_id} not found")
        return brief

    def list_for_product(self, product_id: int, status: Optional[str] = None) -> List[OpportunityBrief]:
        return self.repository.list_for_product(product_id, status)

    def list_for_opportunity(self, opportunity_id: int) -> List[OpportunityBrief]:
        return self.repository.list_for_opportunity(opportunity_id)

    def evidence_details(self, brief: OpportunityBrief) -> List[Dict[str, Any]]:
        return enrich_references(brief.evidence_references, self._db_path)

    # --------------------------------------------------------------- validation

    def _validate(self, brief: OpportunityBrief, pool: Dict[int, str]) -> SectionValidationResult:
        return validate_sections(
            sections=brief.sections,
            required_sections=BRIEF_SECTIONS,
            evidence_required=EVIDENCE_REQUIRED_SECTIONS,
            feedback_pool=pool,
            guardrails=self.vibe.evidence_guardrails,
        )

    def validate(self, brief: OpportunityBrief) -> SectionValidationResult:
        return self._validate(brief, self.feedback_pool(brief.opportunity_id))

    # ------------------------------------------------------------------- review

    def update_section(self, brief_id: int, section: str, content: str, user: str) -> OpportunityBrief:
        if section not in BRIEF_SECTIONS:
            raise ValueError(f"Unknown brief section {section!r}")
        brief = self._require(brief_id)
        if brief.status not in EDITABLE_STATUSES:
            raise InvalidTransitionError(f"A {brief.status} brief cannot be edited")
        old = brief.sections.get(section, "")
        if old == content:
            return brief
        brief.sections[section] = content
        brief.evidence_references = self.validate(brief).evidence_references
        brief.version_history.append(
            version_snapshot(user, {section: {"old": old, "new": content}}, brief.status)
        )
        self.repository.save(brief)
        return self._require(brief_id)

    def transition(self, brief_id: int, new_status: str, user: str) -> OpportunityBrief:
        brief = self._require(brief_id)
        check_transition(brief.status, new_status)
        if new_status == "approved":
            result = self.validate(brief)
            if not result.is_valid:
                problems = len(result.unsupported_claims) + len(result.missing_sections)
                raise BriefValidationError(
                    f"Cannot approve: {problems} evidence issue(s) must be fixed first"
                )
        brief.version_history.append(
            version_snapshot(user, {"status": {"old": brief.status, "new": new_status}}, new_status)
        )
        brief.status = new_status
        self.repository.save(brief)
        return self._require(brief_id)


def list_opportunity_workspace(product_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    Ranked opportunities for the workspace view: score breakdown, cluster
    title, and the status of the newest brief (if any).
    """
    import json

    from productsignal.db.connection import get_connection

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT o.*, c.problem_title, c.feedback_count,
                   (SELECT b.status FROM briefs b WHERE b.opportunity_id = o.opportunity_id
                    ORDER BY b.brief_id DESC LIMIT 1) AS latest_brief_status
            FROM opportunities o
            JOIN clusters c ON c.cluster_id = o.cluster_id
            WHERE o.product_id = ? AND c.status = 'active'
            ORDER BY o.opportunity_score DESC
            """,
            (product_id,),
        ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        for key, default in (("scoring_rationale", {}), ("missing_information", [])):
            try:
                item[key] = json.loads(item[key]) if item.get(key) else default
            except (TypeError, json.JSONDecodeError):
                item[key] = default
        result.append(item)
    return result
