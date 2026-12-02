"""
Service Layer for Experiment Hypothesis Generation.

Orchestrates the generation, validation, and management of experiment hypotheses.
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    Experiment,
    ExperimentGenerationRequest,
    ValidationResult,
    ExperimentError,
    OpportunityNotFoundError,
    OpportunityBriefNotFoundError,
    NoClassifiedFeedbackError,
    ValidationError,
    LLMProviderError,
    DatabaseError,
)
from .engine import ExperimentEngine
from .repository import ExperimentRepository
from .validation import ValidationPipeline
from .models import Experiment, ValidationResult


class ExperimentService:
    """
    Service layer for experiment hypothesis operations.
    
    Orchestrates the generation, validation, and management of experiment hypotheses.
    """
    
    def __init__(
        self,
        engine: Optional['ExperimentEngine'] = None,
        repository: Optional['ExperimentRepository'] = None,
        validation_pipeline: Optional['ValidationPipeline'] = None,
    ):
        """
        Initialize service with dependencies.
        
        Args:
            engine: Experiment generation engine
            repository: Database repository
            validation_pipeline: Validation pipeline
        """
        self.engine = engine or ExperimentEngine()
        self.repository = repository or ExperimentRepository()
        self.validation = validation_pipeline or ValidationPipeline()
    
    def generate_and_store(
        self,
        opportunity_id: int,
        opportunity_brief_id: int,
        temperature: float = 0.1,
    ) -> 'Experiment':
        """
        Generate hypothesis and store in database.
        
        Args:
            opportunity_id: Scored opportunity ID
            opportunity_brief_id: Approved opportunity brief ID
            temperature: Generation temperature
            
        Returns:
            Created Experiment with experiment_id
        """
        from productsignal.scoring.repository import OpportunityRepository
        
        # Verify opportunity exists
        opp_repo = OpportunityRepository()
        opportunity = opp_repo.get_opportunity(opportunity_id)
        if not opportunity:
            raise OpportunityNotFoundError(f"Opportunity {opportunity_id} not found")
        
        # Generate hypothesis
        request = ExperimentGenerationRequest(
            opportunity_id=opportunity_id,
            opportunity_brief_id=opportunity_brief_id,
            temperature=temperature,
        )
        
        experiment = self.engine.generate(
            ExperimentGenerationRequest(
                opportunity_id=opportunity_id,
                opportunity_brief_id=opportunity_brief_id,
                temperature=temperature,
            )
        )
        
        # Set correct IDs
        experiment.opportunity_id = opportunity_id
        experiment.opportunity_brief_id = opportunity_brief_id
        experiment.product_id = opportunity.product_id
        
        # Store in database
        experiment_id = self.repository.create(experiment)
        experiment.experiment_id = experiment_id
        
        return experiment
    
    def get_experiment(self, experiment_id: int) -> Optional[dict]:
        """Get experiment by ID with full content."""
        return self.repository.get(experiment_id)
    
    def update_section(
        self,
        experiment_id: int,
        section_name: str,
        new_content: str,
        user: str,
    ) -> bool:
        """
        Update a specific section of the hypothesis.
        
        Args:
            experiment_id: Experiment ID
            section_name: Section to update (one of the 7 components)
            new_content: New section content
            user: User making the edit
            
        Returns:
            True if updated, False if not found
        """
        experiment = self.repository.get(experiment_id)
        if not experiment:
            return False
        
        # Validate section name
        valid_sections = {
            "problem_statement", "hypothesis_statement", "target_segment",
            "primary_metric", "secondary_metrics", "test_approach", "guardrails"
        }
        if section_name not in valid_sections:
            raise ValueError(f"Invalid section: {section_name}")
        
        # Get current content
        old_content = experiment.get(section_name, "")
        
        # Update section
        updates = {section_name: new_content}
        
        # Add version history
        version_history = experiment.get('version_history', [])
        if isinstance(version_history, str):
            version_history = json.loads(version_history)
        
        version_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "user": user,
            "changes": {section_name: {"old": experiment.get(section_name, ""), "new": new_content}},
            "status_snapshot": experiment.get('status', 'draft'),
        })
        
        updates['version_history'] = version_history
        updates['updated_at'] = datetime.utcnow().isoformat()
        
        return self.repository.update(experiment_id, **updates)
    
    def approve_experiment(self, experiment_id: int, user: str) -> bool:
        """
        Approve an experiment hypothesis.
        
        Validates evidence guardrails, snapshots version, updates status.
        
        Args:
            experiment_id: Experiment ID
            user: User approving
            
        Returns:
            True if approved, False if validation failed
        """
        experiment = self.repository.get(experiment_id)
        if not experiment:
            return False
        
        if experiment.get('status') != 'reviewed':
            # Must be reviewed first
            return False
        
        # Validate guardrails
        from productsignal.config import load_vibe_config
        vibe = load_vibe_config("saas")
        guardrails = vibe.evidence_guardrails if hasattr(vibe, 'evidence_guardrails') else {}
        
        if guardrails.get('require_evidence_references', True):
            evidence_refs = experiment.get('evidence_references', [])
            if isinstance(evidence_refs, str):
                evidence_refs = json.loads(evidence_refs)
            if not evidence_refs:
                raise ValidationError("Cannot approve: hypothesis has no evidence references")
        
        if guardrails.get('max_claims_without_evidence', 0) == 0:
            # Check for unsupported claims
            evidence_refs = experiment.get('evidence_references', [])
            if isinstance(evidence_refs, str):
                evidence_refs = json.loads(evidence_refs)
            # Simple check - in real implementation would validate properly
            if not evidence_refs:
                raise ValidationError("Cannot approve: hypothesis has unsupported claims")
        
        # Snapshot current version
        version_history = experiment.get('version_history', [])
        if isinstance(version_history, str):
            version_history = json.loads(version_history)
        
        version_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "user": user,
            "changes": {"status": {"old": experiment.get('status'), "new": "approved"}},
            "status_snapshot": "approved",
        })
        
        # Update status and version history
        return self.repository.update(
            experiment_id,
            status="approved",
            version_history=version_history,
            updated_at=datetime.utcnow().isoformat()
        )
    
    def archive_experiment(self, experiment_id: int, user: str) -> bool:
        """Archive an experiment hypothesis."""
        experiment = self.repository.get(experiment_id)
        if not experiment:
            return False
        
        version_history = experiment.get('version_history', [])
        if isinstance(version_history, str):
            version_history = json.loads(version_history)
        
        version_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "user": user,
            "changes": {"status": {"old": experiment.get('status'), "new": "archived"}},
            "status_snapshot": "archived",
        })
        
        return self.repository.update(
            experiment_id,
            status="archived",
            version_history=version_history,
            updated_at=datetime.utcnow().isoformat()
        )
    
    def list_experiments(
        self,
        product_id: int,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> List[dict]:
        """List experiments for a product."""
        return self.repository.list_by_product(product_id, status)


class FakeExperimentService:
    """Fake service for testing."""
    
    def __init__(self):
        self.repository = FakeExperimentRepository()
        self.engine = None  # Would be FakeEngine in real implementation
    
    def generate_and_store(self, opportunity_id: int, opportunity_brief_id: int, temperature: float = 0.1):
        from .models import Experiment
        exp = Experiment(
            opportunity_id=opportunity_id,
            opportunity_brief_id=opportunity_brief_id,
            product_id=1,
            status="draft",
            problem_statement="Test problem",
            hypothesis_statement="Test hypothesis",
            target_segment="Test segment",
            primary_metric="Test metric",
            secondary_metrics=[],
            test_approach="Test approach",
            guardrails="Test guardrails",
            evidence_references=[],
        )
        exp_id = self.repository.create(exp)
        return self.repository.get(exp_id)
    
    def get_experiment(self, experiment_id: int):
        return self.repository.get(experiment_id)
    
    def update_section(self, experiment_id: int, section_name: str, new_content: str, user: str) -> bool:
        return True
    
    def approve_experiment(self, experiment_id: int, user: str) -> bool:
        return True
    
    def archive_experiment(self, experiment_id: int, user: str) -> bool:
        return True
    
    def list_experiments(self, product_id: int, status: Optional[str] = None, limit: int = 100):
        return []
    
    def record_actual_results(self, experiment_id: int, actual_metrics: Dict[str, Any], user: str) -> bool:
        return True


class FakeExperimentService:
    """Fake service for testing."""
    
    def __init__(self):
        self.repository = FakeExperimentRepository()
        self.engine = None  # Would be FakeEngine in real implementation
    
    def generate_and_store(self, opportunity_id: int, opportunity_brief_id: int, temperature: float = 0.1):
        from .models import Experiment
        exp = Experiment(
            opportunity_id=opportunity_id,
            opportunity_brief_id=opportunity_brief_id,
            product_id=1,
            status="draft",
            problem_statement="Test problem",
            hypothesis_statement="Test hypothesis",
            target_segment="Test segment",
            primary_metric="Test metric",
            secondary_metrics=[],
            test_approach="Test approach",
            guardrails="Test guardrails",
            evidence_references=[],
        )
        exp_id = self.repository.create(exp)
        return self.repository.get(exp_id)
    
    def get_experiment(self, experiment_id: int):
        return self.repository.get(experiment_id)
    
    def update_section(self, experiment_id: int, section_name: str, new_content: str, user: str) -> bool:
        return True
    
    def approve_experiment(self, experiment_id: int, user: str) -> bool:
        return True
    
    def archive_experiment(self, experiment_id: int, user: str) -> bool:
        return True
    
    def list_experiments(self, product_id: int, status: Optional[str] = None, limit: int = 100):
        return []
    
    def record_actual_results(self, experiment_id: int, actual_metrics: Dict[str, Any], user: str) -> bool:
        return True