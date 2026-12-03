"""Loads the feedback that generated documents may cite."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from productsignal.db.connection import get_connection


@dataclass(frozen=True)
class FeedbackItem:
    feedback_id: int
    text: str
    source: Optional[str] = None
    created_at: Optional[str] = None
    customer_segment: Optional[str] = None
    product_area: Optional[str] = None
    is_representative: bool = False
    similarity_score: Optional[float] = None


def load_cluster_feedback(
    cluster_id: int,
    db_path: Optional[Path] = None,
    limit: Optional[int] = None,
) -> List[FeedbackItem]:
    """Cluster members, representative and most similar first."""
    sql = """
        SELECT f.feedback_id, f.feedback_text, f.source, f.created_at,
               f.customer_segment, f.product_area,
               cf.is_representative, cf.similarity_score
        FROM cluster_feedback cf
        JOIN feedback f ON f.feedback_id = cf.feedback_id
        WHERE cf.cluster_id = ?
        ORDER BY cf.is_representative DESC, cf.similarity_score DESC, f.feedback_id
    """
    params: list = [cluster_id]
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        FeedbackItem(
            feedback_id=row["feedback_id"],
            text=row["feedback_text"],
            source=row["source"],
            created_at=row["created_at"],
            customer_segment=row["customer_segment"],
            product_area=row["product_area"],
            is_representative=bool(row["is_representative"]),
            similarity_score=row["similarity_score"],
        )
        for row in rows
    ]
