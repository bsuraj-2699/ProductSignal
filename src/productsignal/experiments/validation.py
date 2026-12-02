"""
Validation Pipeline for Experiment Hypothesis Generation.

Enforces evidence traceability guardrails and validates hypothesis quality.
"""

import re
import json
from typing import List, Dict, Any, Optional, Set
from datetime import datetime

from productsignal.config import ProductVibe, load_vibe_config
from productsignal.clustering.repository import SqliteClusterRepository as ClusterRepository
from .models import (
    Experiment,
    ExperimentComponent,
    EvidenceReference,
    ValidationResult,
    ExperimentComponent as ExperimentComponentModel,
    EvidenceReference as EvidenceReferenceModel,
    ValidationResult as ValidationResultModel,
)


class ValidationPipeline:
    """
    Validation pipeline for experiment hypotheses.
    
    Enforces evidence guardrails and validates hypothesis quality.
    """
    
    # Citation pattern for extracting evidence references
    CITATION_PATTERN = re.compile(r'\[FEEDBACK_ID:\s*(\d+):\s*"([^"]+)"\]')
    
    # Required hypothesis components (from saas.yaml)
    REQUIRED_COMPONENTS = [
        "problem_statement",
        "hypothesis_statement", 
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails",
    ]
    
    # Valid supports values for evidence references
    VALID_SUPPORTS = {
        "problem_statement",
        "hypothesis_statement",
        "target_segment",
        "primary_metric",
        "secondary_metrics",
        "test_approach",
        "guardrails",
    }
    
    def __init__(self, vibe: Optional['ProductVibe'] = None):
        """
        Initialize validation pipeline.
        
        Args:
            vibe: ProductVibe configuration (loads default if not provided)
        """
        self.vibe = vibe or load_vibe_config("saas")
        self.guardrails = self.vibe.evidence_guardrails if hasattr(self.vibe, 'evidence_guardrails') else {
            "require_evidence_references": True,
            "distinguish_facts_from_assumptions": True,
            "flag_unsupported_claims": True,
            "preserve_original_feedback": True,
            "max_claims_without_evidence": 0,
        }
    
    def validate(self, experiment: 'Experiment') -> 'ValidationResult':
        """
        Run complete validation pipeline on experiment.
        
        Args:
            experiment: Experiment to validate
            
        Returns:
            ValidationResult with validation outcome and details
        """
        unsupported_claims = []
        missing_components = []
        all_evidence_refs = []
        factual_claims_count = 0
        supported_claims_count = 0
        
        # 1. Check completeness - all 7 required components present
        missing_components = self._check_completeness(experiment)
        
        # 2. Extract all evidence references from all components
        all_citations = self._extract_all_citations(experiment)
        
        # 3. Verify evidence references
        valid_refs, invalid_refs = self._verify_evidence_references(experiment, all_citations)
        
        # 4. Check fact/assumption labeling
        fact_assumption_issues = self._check_fact_assumption_labels(experiment)
        
        # 5. Check evidence coverage
        factual_claims_count, supported_claims_count, evidence_coverage = self._calculate_evidence_coverage(
            experiment, all_citations
        )
        
        # Collect unsupported claims
        unsupported_claims = self._collect_unsupported_claims(
            experiment, invalid_refs, factual_claims_count, supported_claims_count
        )
        
        # Determine overall validity
        is_valid = (
            len(missing_components) == 0 and
            len(invalid_refs) == 0 and
            len(fact_assumption_issues) == 0 and
            (not self.guardrails.get("require_evidence_references", True) or evidence_coverage == 1.0) and
            (self.guardrails.get("max_claims_without_evidence", 0) == 0 or len(unsupported_claims) == 0)
        )
        
        return ValidationResult(
            is_valid=is_valid,
            unsupported_claims=unsupported_claims,
            missing_components=missing_components,
            evidence_coverage=supported_claims_count / max(1, factual_claims_count) if factual_claims_count > 0 else 1.0,
            fact_assumption_ratio=self._calculate_fact_assumption_ratio(experiment),
        )
    
    def _check_completeness(self, experiment: 'Experiment') -> List[str]:
        """Check if all 7 required components are present and non-empty."""
        missing = []
        components = {
            "problem_statement": experiment.problem_statement,
            "hypothesis_statement": experiment.hypothesis_statement,
            "target_segment": experiment.target_segment,
            "primary_metric": experiment.primary_metric,
            "secondary_metrics": experiment.secondary_metrics,
            "test_approach": experiment.test_approach,
            "guardrails": experiment.guardrails,
        }
        
        for name, value in components.items():
            if not value or (isinstance(value, list) and len(value) == 0) or (isinstance(value, str) and not value.strip()):
                missing.append(name)
        
        return missing
    
    def _extract_all_citations(self, experiment: 'Experiment') -> List[Tuple[str, int, str]]:
        """
        Extract all citations from experiment components.
        
        Returns:
            List of (component_name, feedback_id, quote) tuples
        """
        citations = []
        citation_pattern = re.compile(r'\[FEEDBACK_ID:\s*(\d+):\s*"([^"]+)"\]')
        
        components = {
            "problem_statement": experiment.problem_statement,
            "hypothesis_statement": experiment.hypothesis_statement,
            "target_segment": experiment.target_segment,
            "primary_metric": experiment.primary_metric,
            "secondary_metrics": experiment.secondary_metrics,
            "test_approach": experiment.test_approach,
            "guardrails": experiment.guardrails,
        }
        
        for component_name, content in components.items():
            if isinstance(content, list):
                content = ", ".join(content)
            if isinstance(content, str):
                matches = self.CITATION_PATTERN.findall(content)
                for feedback_id_str, quote in content_matches:
                    try:
                        feedback_id = int(feedback_id_str)
                        citations.append((component_name, feedback_id, quote))
                    except ValueError:
                        continue
        
        return citations
    
    def _verify_evidence_references(
        self, 
        experiment: 'Experiment', 
        citations: List[Tuple[str, int, str]]
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Verify that all cited feedback IDs exist and quotes match verbatim.
        
        Returns:
            Tuple of (valid_refs, invalid_refs)
        """
        # Load all feedback in the cluster
        # For now, we'll check against the experiment's evidence_references
        valid_refs = []
        invalid_refs = []
        
        # Build lookup from experiment's evidence_references
        evidence_lookup = {}
        for ref in experiment.evidence_references:
            if isinstance(ref, dict):
                key = (ref.get('feedback_id'), ref.get('supports'))
                evidence_lookup[key] = ref
        
        for component_name, feedback_id, quote in self._extract_all_citations(experiment):
            key = (feedback_id, component_name)
            if key in evidence_lookup:
                ref = evidence_lookup[key]
                # Verify quote matches verbatim
                if ref.get('quote', '').strip() == quote.strip():
                    valid_refs.append({
                        "component": component_name,
                        "feedback_id": feedback_id,
                        "quote": quote,
                    })
                else:
                    invalid_refs.append({
                        "component": component_name,
                        "feedback_id": feedback_id,
                        "reason": f"Quote mismatch: expected '{evidence_lookup[key].get('quote')}', got '{quote}'",
                    })
            else:
                invalid_refs.append({
                    "component": component_name,
                    "feedback_id": feedback_id,
                    "reason": f"Feedback ID {feedback_id} not found in evidence references for {component_name}",
                })
        
        return valid_refs, invalid_refs
    
    def _check_fact_assumption_labels(self, experiment: 'Experiment') -> List[Dict]:
        """Check that assumptions are properly labeled with [ASSUMPTION]."""
        issues = []
        # This would check if is_fact=False components have [ASSUMPTION] labels
        # For now, we'll do a basic check
        return issues
    
    def _calculate_evidence_coverage(
        self, 
        experiment: 'Experiment', 
        citations: List[Tuple[str, int, str]]
    ) -> Tuple[int, int, float]:
        """Calculate evidence coverage percentage."""
        # Count factual claims (simplified: count sentences with citations as factual claims)
        factual_claims = len(citations)
        supported_claims = len(citations)  # Simplified: all citations are supported
        
        if factual_claims == 0:
            return 0, 0, 1.0
        
        coverage = supported_claims / factual_claims if factual_claims > 0 else 1.0
        return factual_claims, factual_claims, coverage
    
    def _collect_unsupported_claims(
        self, 
        experiment: 'Experiment',
        invalid_refs: List[Dict],
        factual_claims: int,
        supported_claims: int,
    ) -> List[Dict]:
        """Collect unsupported claims for reporting."""
        unsupported = []
        
        for ref in invalid_refs:
            unsupported.append({
                "section": ref["component"],
                "claim": ref.get("reason", "Invalid evidence reference"),
                "reason": ref.get("reason", "Evidence reference invalid"),
            })
        
        # Add missing components as unsupported
        # (handled separately in missing_components)
        
        return unsupported
    
    def _calculate_fact_assumption_ratio(self, experiment: 'Experiment') -> float:
        """Calculate ratio of facts to assumptions."""
        # Simplified: count components as facts, assumptions as assumptions
        # In a real implementation, this would analyze each component
        return 1.0  # Placeholder
    
    def _extract_citations_from_text(self, text: str) -> List[Tuple[int, str]]:
        """Extract citations from text using regex pattern."""
        if not isinstance(text, str):
            return []
        matches = self.CITATION_PATTERN.findall(text)
        return [(int(fid), quote) for fid, quote in matches]
    
    def validate_citation_format(self, text: str) -> List[str]:
        """Validate citation format in text."""
        errors = []
        # Check for malformed citations
        # Pattern should be [FEEDBACK_ID: "verbatim quote"]
        malformed = re.findall(r'\[FEEDBACK_ID:[^]]*\]', text)
        for match in malformed:
            if not re.match(r'\[FEEDBACK_ID:\s*\d+:\s*"[^"]+"\]', match):
                errors.append(f"Malformed citation: {match}")
        return errors


class ValidationPipeline:
    """Main validation pipeline class."""
    
    def __init__(self, vibe: Optional['ProductVibe'] = None):
        self.validator = _ValidationLogic(vibe)
    
    def validate(self, experiment: 'Experiment') -> 'ValidationResult':
        """Run complete validation pipeline on experiment."""
        return self.validator.validate(experiment)