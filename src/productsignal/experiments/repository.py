"""SQLite persistence for experiment hypotheses (`experiments` table, spec 009)."""

import json
import sqlite3
from pathlib import Path
from typing import List, Optional

from productsignal.db.connection import get_connection

from .models import COMPONENTS, DatabaseError, Experiment

_TEXT_COLUMNS = [c for c in COMPONENTS if c != "secondary_metrics"]
_JSON_COLUMNS = ["secondary_metrics", "evidence_references", "version_history", "actual_results", "generation_metadata"]


def _loads(raw, default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


class ExperimentRepository:
    def __init__(self, db_path: Optional[Path] = None):
        self._db_path = db_path

    @staticmethod
    def _json_values(exp: Experiment) -> list:
        return [
            json.dumps(exp.secondary_metrics),
            json.dumps([r.model_dump() for r in exp.evidence_references]),
            json.dumps(exp.version_history),
            json.dumps([r.model_dump() for r in exp.actual_results]),
            json.dumps(exp.generation_metadata),
        ]

    @staticmethod
    def _row_to_experiment(row) -> Experiment:
        data = dict(row)
        return Experiment(
            experiment_id=data["experiment_id"],
            opportunity_id=data["opportunity_id"],
            opportunity_brief_id=data["opportunity_brief_id"],
            product_id=data["product_id"],
            status=data["status"],
            **{c: data.get(c) or "" for c in _TEXT_COLUMNS},
            secondary_metrics=_loads(data.get("secondary_metrics"), []),
            evidence_references=_loads(data.get("evidence_references"), []),
            version_history=_loads(data.get("version_history"), []),
            actual_results=_loads(data.get("actual_results"), []),
            generation_metadata=_loads(data.get("generation_metadata"), {}),
            generated_at=data.get("generated_at"),
            updated_at=data.get("updated_at"),
        )

    def create(self, exp: Experiment) -> int:
        columns = ["opportunity_id", "opportunity_brief_id", "product_id", "status", *_TEXT_COLUMNS, *_JSON_COLUMNS]
        values = [
            exp.opportunity_id, exp.opportunity_brief_id, exp.product_id, exp.status,
            *(getattr(exp, c) for c in _TEXT_COLUMNS),
            *self._json_values(exp),
        ]
        try:
            with get_connection(self._db_path) as conn:
                cursor = conn.execute(
                    f"INSERT INTO experiments ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                    values,
                )
                conn.commit()
                return cursor.lastrowid
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to create experiment: {exc}") from exc

    def update(self, exp: Experiment) -> None:
        assignments = ["status = ?", *(f"{c} = ?" for c in _TEXT_COLUMNS), *(f"{c} = ?" for c in _JSON_COLUMNS)]
        values = [exp.status, *(getattr(exp, c) for c in _TEXT_COLUMNS), *self._json_values(exp), exp.experiment_id]
        try:
            with get_connection(self._db_path) as conn:
                conn.execute(f"UPDATE experiments SET {', '.join(assignments)} WHERE experiment_id = ?", values)
                conn.commit()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to update experiment {exp.experiment_id}: {exc}") from exc

    def get(self, experiment_id: int) -> Optional[Experiment]:
        with get_connection(self._db_path) as conn:
            row = conn.execute("SELECT * FROM experiments WHERE experiment_id = ?", (experiment_id,)).fetchone()
        return self._row_to_experiment(row) if row else None

    def _list(self, where: str, params: list) -> List[Experiment]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                f"SELECT * FROM experiments WHERE {where} ORDER BY experiment_id DESC", params
            ).fetchall()
        return [self._row_to_experiment(r) for r in rows]

    def get_by_opportunity(self, opportunity_id: int) -> List[Experiment]:
        return self._list("opportunity_id = ?", [opportunity_id])

    def get_by_brief(self, opportunity_brief_id: int) -> List[Experiment]:
        return self._list("opportunity_brief_id = ?", [opportunity_brief_id])

    def list_by_product(self, product_id: int, status: Optional[str] = None) -> List[Experiment]:
        if status:
            return self._list("product_id = ? AND status = ?", [product_id, status])
        return self._list("product_id = ?", [product_id])
