"""SQLite persistence for draft PRDs (`prds` table)."""

import json
from pathlib import Path
from typing import List, Optional

from productsignal.db.connection import get_connection

from .models import PRD, PRD_SECTIONS

_JSON_COLUMNS = ("evidence_references", "version_history", "generation_metadata")


def _loads(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


class PRDRepository:
    def __init__(self, db_path: Optional[Path] = None):
        self._db_path = db_path

    @staticmethod
    def _row_to_prd(row) -> PRD:
        data = dict(row)
        return PRD(
            prd_id=data["prd_id"],
            opportunity_brief_id=data["opportunity_brief_id"],
            experiment_id=data["experiment_id"],
            opportunity_id=data["opportunity_id"],
            product_id=data["product_id"],
            status=data["status"],
            sections={name: data.get(name) or "" for name in PRD_SECTIONS},
            evidence_references=_loads(data.get("evidence_references"), []),
            version_history=_loads(data.get("version_history"), []),
            generation_metadata=_loads(data.get("generation_metadata"), {}),
            generated_at=data.get("generated_at"),
            updated_at=data.get("updated_at"),
        )

    @staticmethod
    def _json(prd: PRD) -> list:
        return [json.dumps(prd.evidence_references), json.dumps(prd.version_history), json.dumps(prd.generation_metadata)]

    def create(self, prd: PRD) -> int:
        columns = ["opportunity_brief_id", "experiment_id", "opportunity_id", "product_id", "status",
                   *PRD_SECTIONS, *_JSON_COLUMNS]
        values = [prd.opportunity_brief_id, prd.experiment_id, prd.opportunity_id, prd.product_id, prd.status,
                  *(prd.sections.get(s, "") for s in PRD_SECTIONS), *self._json(prd)]
        with get_connection(self._db_path) as conn:
            cursor = conn.execute(
                f"INSERT INTO prds ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})", values
            )
            conn.commit()
            return cursor.lastrowid

    def save(self, prd: PRD) -> None:
        assignments = ["status = ?", *(f"{s} = ?" for s in PRD_SECTIONS), *(f"{c} = ?" for c in _JSON_COLUMNS)]
        values = [prd.status, *(prd.sections.get(s, "") for s in PRD_SECTIONS), *self._json(prd), prd.prd_id]
        with get_connection(self._db_path) as conn:
            conn.execute(f"UPDATE prds SET {', '.join(assignments)} WHERE prd_id = ?", values)
            conn.commit()

    def get(self, prd_id: int) -> Optional[PRD]:
        with get_connection(self._db_path) as conn:
            row = conn.execute("SELECT * FROM prds WHERE prd_id = ?", (prd_id,)).fetchone()
        return self._row_to_prd(row) if row else None

    def _list(self, where: str, params: list) -> List[PRD]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(f"SELECT * FROM prds WHERE {where} ORDER BY prd_id DESC", params).fetchall()
        return [self._row_to_prd(r) for r in rows]

    def list_for_brief(self, brief_id: int) -> List[PRD]:
        return self._list("opportunity_brief_id = ?", [brief_id])

    def list_for_product(self, product_id: int, status: Optional[str] = None) -> List[PRD]:
        if status:
            return self._list("product_id = ? AND status = ?", [product_id, status])
        return self._list("product_id = ?", [product_id])
