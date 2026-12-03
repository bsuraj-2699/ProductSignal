"""Audit-trail and evidence-display helpers shared by reviewed documents."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from productsignal.db.connection import get_connection


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def version_snapshot(user: str, changes: Dict[str, Any], status: str) -> Dict[str, Any]:
    """VersionSnapshot as stored in version_history JSON arrays."""
    return {
        "timestamp": utc_now_iso(),
        "user": user,
        "changes": changes,
        "status_snapshot": status,
    }


def enrich_references(
    references: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Attach the original feedback record to each evidence reference."""
    ids = sorted({ref["feedback_id"] for ref in references})
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""SELECT feedback_id, external_id, feedback_text, source, created_at,
                       customer_segment, product_area
                FROM feedback WHERE feedback_id IN ({placeholders})""",
            ids,
        ).fetchall()
    by_id = {row["feedback_id"]: dict(row) for row in rows}
    return [{**ref, **by_id.get(ref["feedback_id"], {})} for ref in references]
