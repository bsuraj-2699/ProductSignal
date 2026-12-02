# Contract: OpportunityRepository

**Feature**: Opportunity Scoring  
**Protocol**: Python class (repository pattern)  
**Purpose**: CRUD operations for opportunities and opportunity evidence

```python
from typing import Protocol, List, Optional, Dict, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

@dataclass(frozen=True)
class Opportunity:
    """Opportunity entity matching `opportunities` table."""
    opportunity_id: int
    product_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str]
    missing_information: Optional[List[str]]
    status: str  # 'identified', 'reviewed', 'approved', 'rejected', 'archived'
    created_at: datetime
    updated_at: datetime

@dataclass(frozen=True)
class OpportunityEvidence:
    """Opportunity evidence entity matching `opportunity_evidence` table."""
    evidence_id: int
    opportunity_id: int
    feedback_id: Optional[int]
    evidence_type: str  # 'direct_quote', 'aggregated_statistic', 'pattern_observation'
    relevance_score: float
    note: Optional[str]
    created_at: datetime

@dataclass(frozen=True)
class OpportunityCreate:
    """Input for creating a new opportunity."""
    product_id: int
    cluster_id: int
    opportunity_score: float
    frequency_score: int
    severity_score: int
    segment_impact_score: int
    recency_score: int
    business_relevance_score: int
    scoring_weights: Dict[str, float]
    scoring_rationale: Optional[str]
    missing_information: Optional[List[str]]

@dataclass(frozen=True)
class OpportunityUpdate:
    """Input for updating an existing opportunity."""
    opportunity_score: Optional[float] = None
    scoring_rationale: Optional[str] = None
    missing_information: Optional[List[str]] = None
    status: Optional[str] = None

@dataclass(frozen=True)
class EvidenceCreate:
    """Input for creating opportunity evidence."""
    opportunity_id: int
    feedback_id: Optional[int]
    evidence_type: str
    relevance_score: float
    note: Optional[str]

class OpportunityRepository(Protocol):
    """Contract for opportunity persistence operations."""
    
    def create_opportunity(self, create: OpportunityCreate, evidence_list: List[EvidenceCreate] = None) -> Opportunity:
        """
        Create a new opportunity with optional evidence links.
        
        Args:
            create: Opportunity data
            evidence_list: Optional list of evidence to link
            
        Returns:
            Created Opportunity with assigned opportunity_id
            
        Raises:
            RepositoryError: If DB operation fails
        """
        ...
    
    def get_opportunity(self, opportunity_id: int) -> Optional[Opportunity]:
        """Get opportunity by ID."""
        ...
    
    def get_opportunities_by_product(self, product_id: int, status: Optional[str] = None) -> List[Opportunity]:
        """Get all opportunities for a product, optionally filtered by status."""
        ...
    
    def get_active_opportunities(self, product_id: int) -> List[Opportunity]:
        """Get all active (non-archived) opportunities for a product, sorted by score DESC."""
        ...
    
    def update_opportunity(self, opportunity_id: int, update: OpportunityUpdate) -> Optional[Opportunity]:
        """Update opportunity metadata."""
        ...
    
    def delete_opportunity(self, opportunity_id: int) -> bool:
        """Delete opportunity (cascades to evidence)."""
        ...
    
    def archive_opportunities(self, product_id: int) -> int:
        """
        Archive all active opportunities for a product (status='active' → 'archived').
        
        Returns:
            Number of opportunities archived
        """
        ...
    
    def get_opportunity_evidence(self, opportunity_id: int) -> List[OpportunityEvidence]:
        """Get all evidence for an opportunity."""
        ...
    
    def add_evidence(self, create: EvidenceCreate) -> OpportunityEvidence:
        """Add evidence to an opportunity."""
        ...
    
    def get_opportunity_with_evidence(self, opportunity_id: int) -> Optional[Dict]:
        """Get opportunity with all linked evidence for detail view."""
        ...


class RepositoryError(Exception):
    """Raised when repository operations fail."""
    pass
```

### Implementation: `SqliteOpportunityRepository`

**Location**: `src/productsignal/prioritization/repository.py`

```python
import json
import sqlite3
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

from ...db.connection import get_connection, execute_query, execute_write
from ..models import Opportunity, OpportunityEvidence, OpportunityCreate, OpportunityUpdate, EvidenceCreate


class RepositoryError(Exception):
    """Raised when repository operations fail."""
    pass


class SqliteOpportunityRepository:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path
    
    def create_opportunity(self, create: OpportunityCreate, evidence_list: List[Dict] = None) -> Opportunity:
        with get_connection(self.db_path) as conn:
            # Insert opportunity
            cursor = conn.execute("""
                INSERT INTO opportunities (
                    product_id, cluster_id, opportunity_score,
                    frequency_score, severity_score, segment_impact_score,
                    recency_score, business_relevance_score,
                    scoring_weights, scoring_rationale, missing_information, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'identified')
            """, (
                create.product_id,
                create.cluster_id,
                create.opportunity_score,
                create.frequency_score,
                create.severity_score,
                create.segment_impact_score,
                create.recency_score,
                create.business_relevance_score,
                json.dumps(create.scoring_weights),
                create.scoring_rationale,
                json.dumps(create.missing_information) if create.missing_information else None,
            ))
            opportunity_id = cursor.lastrowid
            
            # Insert evidence if provided
            if evidence_list:
                for ev in evidence_list:
                    conn.execute("""
                        INSERT INTO opportunity_evidence (
                            opportunity_id, feedback_id, evidence_type, relevance_score, note
                        ) VALUES (?, ?, ?, ?, ?)
                    """, (
                        opportunity_id,
                        ev.feedback_id,
                        ev.evidence_type,
                        ev.relevance_score,
                        ev.note,
                    ))
            
            conn.commit()
            return self.get_opportunity(opportunity_id)
    
    def get_opportunity(self, opportunity_id: int) -> Optional[Opportunity]:
        row = execute_query(
            "SELECT * FROM opportunities WHERE opportunity_id = ?",
            (opportunity_id,), self.db_path, fetch="one"
        )
        if not row:
            return None
        return self._row_to_opportunity(row)
    
    def get_opportunities_by_product(self, product_id: int, status: Optional[str] = None) -> List[Opportunity]:
        if status:
            rows = execute_query(
                "SELECT * FROM opportunities WHERE product_id = ? AND status = ? ORDER BY opportunity_score DESC",
                (product_id, status), self.db_path, fetch="all"
            )
        else:
            rows = execute_query(
                "SELECT * FROM opportunities WHERE product_id = ? ORDER BY opportunity_score DESC",
                (product_id,), self.db_path, fetch="all"
            )
        return [self._row_to_opportunity(row) for row in rows]
    
    def get_active_opportunities(self, product_id: int) -> List[Opportunity]:
        """Get all active (non-archived) opportunities for a product, sorted by score DESC."""
        return self.get_opportunities_by_product(product_id, status=None)
    
    def update_opportunity(self, opportunity_id: int, update: OpportunityUpdate) -> Optional[Opportunity]:
        fields, params = [], []
        if update.opportunity_score is not None:
            fields.append("opportunity_score = ?")
            params.append(update.opportunity_score)
        if update.scoring_rationale is not None:
            fields.append("scoring_rationale = ?")
            params.append(update.scoring_rationale)
        if update.missing_information is not None:
            fields.append("missing_information = ?")
            params.append(json.dumps(update.missing_information) if update.missing_information else None)
        if update.status is not None:
            fields.append("status = ?")
            params.append(update.status)
        
        if not fields:
            return self.get_opportunity(opportunity_id)
        
        params.append(opportunity_id)
        execute_write(
            f"UPDATE opportunities SET {', '.join(fields)} WHERE opportunity_id = ?",
            tuple(params), self.db_path
        )
        return self.get_opportunity(opportunity_id)
    
    def delete_opportunity(self, opportunity_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM opportunities WHERE opportunity_id = ?", (opportunity_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    def archive_opportunities(self, product_id: int) -> int:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("""
                UPDATE opportunities SET status = 'archived' 
                WHERE product_id = ? AND status != 'archived'
            """, (product_id,))
            conn.commit()
            return cursor.rowcount
    
    def get_opportunity_evidence(self, opportunity_id: int) -> List[OpportunityEvidence]:
        rows = execute_query("""
            SELECT * FROM opportunity_evidence WHERE opportunity_id = ?
        """, (opportunity_id,), self.db_path, fetch="all")
        return [self._row_to_evidence(row) for row in rows]
    
    def add_evidence(self, create: EvidenceCreate) -> OpportunityEvidence:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("""
                INSERT INTO opportunity_evidence (opportunity_id, feedback_id, evidence_type, relevance_score, note)
                VALUES (?, ?, ?, ?, ?)
            """, (
                create.opportunity_id,
                create.feedback_id,
                create.evidence_type,
                create.relevance_score,
                create.note,
            ))
            conn.commit()
            evidence_id = cursor.lastrowid
            return self.get_evidence_by_id(evidence_id)
    
    def get_opportunity_with_evidence(self, opportunity_id: int) -> Optional[Dict]:
        opp = self.get_opportunity(opportunity_id)
        if not opp:
            return None
        evidence = self.get_opportunity_evidence(opportunity_id)
        return {
            "opportunity": opp,
            "evidence": [
                {
                    "evidence_id": e.evidence_id,
                    "opportunity_id": e.opportunity_id,
                    "feedback_id": e.feedback_id,
                    "evidence_type": e.evidence_type,
                    "relevance_score": e.relevance_score,
                    "note": e.note,
                }
                for e in evidence
            ],
        }
    
    def _row_to_opportunity(self, row: sqlite3.Row) -> Opportunity:
        return Opportunity(
            opportunity_id=row["opportunity_id"],
            product_id=row["product_id"],
            cluster_id=row["cluster_id"],
            opportunity_score=row["opportunity_score"],
            frequency_score=row["frequency_score"],
            severity_score=row["severity_score"],
            segment_impact_score=row["segment_impact_score"],
            recency_score=row["recency_score"],
            business_relevance_score=row["business_relevance_score"],
            scoring_weights=json.loads(row["scoring_weights"]) if row["scoring_weights"] else {},
            scoring_rationale=row["scoring_rationale"],
            missing_information=json.loads(row["missing_information"]) if row["missing_information"] else [],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else datetime.now(),
            updated_at=datetime.fromisoformat(row["updated_at"]) if row["updated_at"] else datetime.now(),
        )
    
    def _row_to_evidence(self, row: sqlite3.Row) -> OpportunityEvidence:
        return OpportunityEvidence(
            evidence_id=row["evidence_id"],
            opportunity_id=row["opportunity_id"],
            feedback_id=row["feedback_id"],
            evidence_type=row["evidence_type"],
            relevance_score=row["relevance_score"],
            note=row["note"],
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else datetime.now(),
        )
    
    def get_evidence_by_id(self, evidence_id: int) -> OpportunityEvidence:
        row = execute_query(
            "SELECT * FROM opportunity_evidence WHERE evidence_id = ?",
            (evidence_id,), self.db_path, fetch="one"
        )
        return self._row_to_evidence(row) if row else None


class FakeOpportunityRepository:
    """In-memory fake for unit tests."""
    
    def __init__(self):
        self._opportunities: Dict[int, Opportunity] = {}
        self._evidence: Dict[int, OpportunityEvidence] = {}
        self._next_opp_id = 1
        self._next_ev_id = 1
    
    def create_opportunity(self, create: OpportunityCreate, evidence_list: List[Dict] = None) -> Opportunity:
        opp = Opportunity(
            opportunity_id=self._next_opp_id,
            product_id=create.product_id,
            cluster_id=create.cluster_id,
            opportunity_score=create.opportunity_score,
            frequency_score=create.frequency_score,
            severity_score=create.severity_score,
            segment_impact_score=create.segment_impact_score,
            recency_score=create.recency_score,
            business_relevance_score=create.business_relevance_score,
            scoring_weights=create.scoring_weights,
            scoring_rationale=create.scoring_rationale,
            missing_information=create.missing_information or [],
            status="identified",
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        self._opportunities[self._next_opp_id] = opp
        if evidence_list:
            for ev in evidence_list:
                evidence = OpportunityEvidence(
                    evidence_id=self._next_ev_id,
                    opportunity_id=self._next_opp_id,
                    feedback_id=ev.feedback_id,
                    evidence_type=ev.evidence_type,
                    relevance_score=ev.relevance_score,
                    note=ev.note,
                    created_at=datetime.now(),
                )
                self._evidence[self._next_ev_id] = evidence
                self._next_ev_id += 1
        self._next_opp_id += 1
        return opp
    
    def get_opportunity(self, opportunity_id: int) -> Optional[Opportunity]:
        return self._opportunities.get(opportunity_id)
    
    def get_opportunities_by_product(self, product_id: int, status: Optional[str] = None) -> List[Opportunity]:
        opps = [o for o in self._opportunities.values() if o.product_id == product_id]
        if status:
            opps = [o for o in opps if o.status == status]
        return sorted(opps, key=lambda o: -o.opportunity_score)
    
    def get_active_opportunities(self, product_id: int) -> List[Opportunity]:
        return self.get_opportunities_by_product(product_id, status="archived")  # Exclude archived
    
    def update_opportunity(self, opportunity_id: int, update: OpportunityUpdate) -> Optional[Opportunity]:
        opp = self._opportunities.get(opportunity_id)
        if not opp:
            return None
        from dataclasses import replace
        updates = {}
        if update.opportunity_score is not None:
            updates["opportunity_score"] = update.opportunity_score
        if update.scoring_rationale is not None:
            updates["scoring_rationale"] = update.scoring_rationale
        if update.missing_information is not None:
            updates["missing_information"] = update.missing_information
        if update.status is not None:
            updates["status"] = update.status
        if updates:
            from dataclasses import replace
            updated = replace(opp, **updates, updated_at=datetime.now())
            self._opportunities[opportunity_id] = updated
            return updated
        return opp
    
    def delete_opportunity(self, opportunity_id: int) -> bool:
        if opportunity_id in self._opportunities:
            del self._opportunities[opportunity_id]
            # Delete evidence
            keys_to_del = [k for k, v in self._evidence.items() if v.opportunity_id == opportunity_id]
            for k in keys_to_del:
                del self._evidence[k]
            return True
        return False
    
    def archive_opportunities(self, product_id: int) -> int:
        count = 0
        for opp in self._opportunities.values():
            if opp.product_id == product_id and opp.status != "archived":
                from dataclasses import replace
                self._opportunities[opp.opportunity_id] = replace(opp, status="archived")
                count += 1
        return count
    
    def get_opportunity_evidence(self, opportunity_id: int) -> List[OpportunityEvidence]:
        return [e for e in self._evidence.values() if e.opportunity_id == opportunity_id]
    
    def add_evidence(self, create: EvidenceCreate) -> OpportunityEvidence:
        evidence = OpportunityEvidence(
            evidence_id=self._next_ev_id,
            opportunity_id=create.opportunity_id,
            feedback_id=create.feedback_id,
            evidence_type=create.evidence_type,
            relevance_score=create.relevance_score,
            note=create.note,
            created_at=datetime.now(),
        )
        self._evidence[self._next_ev_id] = evidence
        self._next_ev_id += 1
        return evidence
    
    def get_opportunity_with_evidence(self, opportunity_id: int) -> Optional[Dict]:
        opp = self.get_opportunity(opportunity_id)
        if not opp:
            return None
        evidence = self.get_opportunity_evidence(opportunity_id)
        return {
            "opportunity": {
                "opportunity_id": opp.opportunity_id,
                "product_id": opp.product_id,
                "cluster_id": opp.cluster_id,
                "opportunity_score": opp.opportunity_score,
                "frequency_score": opp.frequency_score,
                "severity_score": opp.severity_score,
                "segment_impact_score": opp.segment_impact_score,
                "recency_score": opp.recency_score,
                "business_relevance_score": opp.business_relevance_score,
                "scoring_weights": opp.scoring_weights,
                "scoring_rationale": opp.scoring_rationale,
                "missing_information": opp.missing_information,
                "status": opp.status,
                "created_at": opp.created_at.isoformat() if opp.created_at else "",
                "updated_at": opp.updated_at.isoformat() if opp.updated_at else "",
            },
            "evidence": [
                {
                    "evidence_id": e.evidence_id,
                    "opportunity_id": e.opportunity_id,
                    "feedback_id": e.feedback_id,
                    "evidence_type": e.evidence_type,
                    "relevance_score": e.relevance_score,
                    "note": e.note,
                }
                for e in evidence
            ],
        }