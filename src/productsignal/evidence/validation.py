"""
Section-level evidence validation.

Rules (driven by the vibe's evidence_guardrails):
- Every required section must be present and non-empty.
- Every citation anywhere must reference feedback from the source pool and
  quote it verbatim. Fabricated or paraphrased citations always fail.
- In evidence-required sections every sentence must cite feedback or be
  labelled [ASSUMPTION]; uncited sentences are unsupported claims.
  `max_claims_without_evidence` sets how many are tolerated (SaaS: 0).
- With `require_evidence_references`, the document needs at least one
  verified citation overall.
"""

from typing import Any, Dict, Iterable, List, Mapping, Set, Union

from pydantic import BaseModel, Field

from productsignal.config import EvidenceGuardrails

from .citations import (
    is_assumption,
    is_trivial,
    parse_citations,
    split_claims,
    verify_citation,
)

SectionValue = Union[str, List[str], None]


class SectionValidationResult(BaseModel):
    is_valid: bool
    unsupported_claims: List[Dict[str, Any]] = Field(default_factory=list)
    missing_sections: List[str] = Field(default_factory=list)
    evidence_coverage: float = Field(ge=0.0, le=1.0)
    fact_assumption_ratio: float = Field(ge=0.0)
    fact_count: int = 0
    assumption_count: int = 0
    evidence_references: List[Dict[str, Any]] = Field(default_factory=list)

    @property
    def missing_components(self) -> List[str]:
        """Experiment-spec name for missing_sections."""
        return self.missing_sections


def _as_text(value: SectionValue) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(v) for v in value if str(v).strip())
    return str(value)


def validate_sections(
    sections: Mapping[str, SectionValue],
    required_sections: Iterable[str],
    evidence_required: Set[str],
    feedback_pool: Dict[int, str],
    guardrails: EvidenceGuardrails,
) -> SectionValidationResult:
    missing: List[str] = []
    unsupported: List[Dict[str, Any]] = []
    references: List[Dict[str, Any]] = []
    seen_refs = set()
    claims_needing_support = 0
    supported_claims = 0
    fact_count = 0
    assumption_count = 0
    uncited_count = 0

    for name in required_sections:
        text = _as_text(sections.get(name))
        if not text.strip():
            missing.append(name)
            continue

        # Every citation must verify, whichever section it is in.
        for citation in parse_citations(text):
            reason = verify_citation(citation, feedback_pool)
            if reason:
                unsupported.append({"section": name, "claim": citation.quote, "reason": reason})
                continue
            key = (citation.feedback_id, citation.quote, name)
            if key not in seen_refs:
                seen_refs.add(key)
                references.append(
                    {"feedback_id": citation.feedback_id, "quote": citation.quote, "supports": name}
                )

        for claim in split_claims(text):
            if is_trivial(claim):
                continue
            if is_assumption(claim):
                assumption_count += 1
                continue
            cited = parse_citations(claim)
            if cited:
                fact_count += 1
            if name not in evidence_required:
                continue
            claims_needing_support += 1
            if cited and all(verify_citation(c, feedback_pool) is None for c in cited):
                supported_claims += 1
            elif not cited:
                uncited_count += 1
                unsupported.append(
                    {"section": name, "claim": claim, "reason": "Factual claim has no evidence citation"}
                )

    if guardrails.require_evidence_references and not references:
        unsupported.append(
            {"section": "*", "claim": "", "reason": "No evidence references: at least one verified citation is required"}
        )

    coverage = supported_claims / claims_needing_support if claims_needing_support else 1.0
    invalid_or_missing_refs = len(unsupported) - uncited_count
    is_valid = (
        not missing
        and invalid_or_missing_refs == 0
        and uncited_count <= guardrails.max_claims_without_evidence
    )

    return SectionValidationResult(
        is_valid=is_valid,
        unsupported_claims=unsupported,
        missing_sections=missing,
        evidence_coverage=coverage,
        fact_assumption_ratio=fact_count / max(1, assumption_count),
        fact_count=fact_count,
        assumption_count=assumption_count,
        evidence_references=references,
    )
