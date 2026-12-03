"""SQLite persistence for opportunity briefs (existing `briefs` table)."""

import json
from pathlib import Path
from typing import List, Optional

from productsignal.db.connection import get_connection

from .models import BRIEF_SECTIONS, OpportunityBrief

_JSON_COLUMNS = ("evidence_references", "version_history", "generation_metadata")


def _loads(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


class BriefRepository:
    def __init__(self, db_path: Optional[Path] = None):
        self._db_path = db_path

    def _row_to_brief(self, row) -> OpportunityBrief:
        data = dict(row)
        return OpportunityBrief(
            brief_id=data["brief_id"],
            opportunity_id=data["opportunity_id"],
            product_id=data["product_id"],
            status=data["status"] or "draft",
            sections={name: data.get(name) or "" for name in BRIEF_SECTIONS},
            evidence_references=_loads(data.get("evidence_references"), []),
            version_history=_loads(data.get("version_history"), []),
            generation_metadata=_loads(data.get("generation_metadata"), {}),
            generated_at=data.get("generated_at"),
            updated_at=data.get("updated_at"),
        )

    def create(self, brief: OpportunityBrief) -> int:
        columns = ["opportunity_id", "product_id", "status", *BRIEF_SECTIONS, *_JSON_COLUMNS]
        values = [
            brief.opportunity_id,
            brief.product_id,
            brief.status,
            *(brief.sections.get(name, "") for name in BRIEF_SECTIONS),
            json.dumps(brief.evidence_references),
            json.dumps(brief.version_history),
            json.dumps(brief.generation_metadata),
        ]
        placeholders = ", ".join("?" for _ in columns)
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                f"INSERT INTO briefs ({', '.join(columns)}) VALUES ({placeholders})", values
            )
            conn.commit()
            return cursor.lastrowid

    def save(self, brief: OpportunityBrief) -> None:
        """Persist status, sections and JSON fields of an existing brief."""
        assignments = ["status = ?", *(f"{name} = ?" for name in BRIEF_SECTIONS),
                       *(f"{col} = ?" for col in _JSON_COLUMNS)]
        values = [
            brief.status,
            *(brief.sections.get(name, "") for name in BRIEF_SECTIONS),
            json.dumps(brief.evidence_references),
            json.dumps(brief.version_history),
            json.dumps(brief.generation_metadata),
            brief.brief_id,
        ]
        with get_connection(self._db_path) as conn:
            conn.execute(f"UPDATE briefs SET {', '.join(assignments)} WHERE brief_id = ?", values)
            conn.commit()

    def get(self, brief_id: int) -> Optional[OpportunityBrief]:
        with get_connection(self._db_path) as conn:
            row = conn.execute("SELECT * FROM briefs WHERE brief_id = ?", (brief_id,)).fetchone()
        return self._row_to_brief(row) if row else None

    def list_for_opportunity(self, opportunity_id: int) -> List[OpportunityBrief]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM briefs WHERE opportunity_id = ? ORDER BY brief_id DESC",
                (opportunity_id,),
            ).fetchall()
        return [self._row_to_brief(r) for r in rows]

    def list_for_product(self, product_id: int, status: Optional[str] = None) -> List[OpportunityBrief]:
        sql = "SELECT * FROM briefs WHERE product_id = ?"
        params: list = [product_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY brief_id DESC"
        with get_connection(self._db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_brief(r) for r in rows]
