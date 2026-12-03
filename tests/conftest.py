"""
Pytest configuration and fixtures for ProductSignal tests.
"""

import pytest
import tempfile
from pathlib import Path
import sys

# Add src to path - anchored to project root, not CWD
project_root = Path(__file__).parent.parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))


@pytest.fixture(scope="function")
def clean_db():
    """Provide a clean database for each test - creates a fresh temp database."""
    import tempfile
    from productsignal.db.connection import initialize_database

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    try:
        # Initialize schema
        initialize_database(db_path)
        yield db_path
    finally:
        # Cleanup
        if db_path.exists():
            db_path.unlink()


@pytest.fixture
def sample_saas_vibe():
    """Load the SaaS vibe configuration for testing."""
    from productsignal.config import load_vibe_config
    return load_vibe_config("saas")


@pytest.fixture
def sample_feedback_data():
    """Sample feedback data for testing."""
    return {
        "feedback_id": "EXT-123",
        "feedback_text": "The dashboard takes forever to load when I have more than 50 projects.",
        "source": "support_ticket",
        "created_at": "2024-01-15T10:30:00",
        "customer_segment": "enterprise",
        "product_area": "dashboard",
        "rating": 2,
        "original_category": "performance",
    }


@pytest.fixture
def sample_product_context():
    """Sample product context for testing."""
    from productsignal.product_context.repository import ProductContextCreate
    return ProductContextCreate(
        name="TestSaaS",
        product_type="service_based",
        category="saas",
        target_customers="SMBs",
        primary_use_case="Project management",
        key_features=["tasks", "reporting", "integrations"],
        description="Test SaaS product",
        vibe_key="saas",
    )

# ---------------------------------------------------------------------------
# Seeded cluster for brief / experiment tests
# ---------------------------------------------------------------------------

SEEDED_FEEDBACK = [
    ("Setting up automations is confusing and I gave up after an hour.", "support_ticket", "smb", "high"),
    ("We opened three support tickets about automation triggers not firing.", "support_ticket", "enterprise", "high"),
    ("The automation builder needs a guided setup, the docs are outdated.", "survey", "smb", "medium"),
    ("I could not figure out how to chain two automations together.", "app_review", "smb", "medium"),
]


@pytest.fixture
def seeded_db(monkeypatch, tmp_path):
    """
    Isolated database with one active SaaS product, four classified feedback
    records, and one active cluster containing them. PRODUCTSIGNAL_DB_PATH is
    pointed at it so code using the default connection sees the same data.

    Yields a dict: db_path, product_id, cluster_id, feedback_ids, feedback_text.
    """
    from productsignal.db.connection import get_connection, initialize_database

    db_path = tmp_path / "seeded.db"
    monkeypatch.setenv("PRODUCTSIGNAL_DB_PATH", str(db_path))
    initialize_database(db_path)

    with get_connection(db_path) as conn:
        product_id = conn.execute(
            """INSERT INTO products (name, product_type, category, target_customers,
                   primary_use_case, key_features, description, vibe_key, is_active)
               VALUES ('FlowDesk', 'service_based', 'saas', 'Operations teams at SMBs',
                   'Workflow automation', '["automations"]', 'Automation SaaS', 'saas', 1)"""
        ).lastrowid
        cluster_id = conn.execute(
            """INSERT INTO clusters (product_id, problem_title, problem_description,
                   feedback_count, cluster_confidence, status)
               VALUES (?, 'Automation setup is confusing',
                   'Customers struggle to configure automations', 4, 0.82, 'active')""",
            (product_id,),
        ).lastrowid
        feedback_ids = []
        for i, (text, source, segment, severity) in enumerate(SEEDED_FEEDBACK):
            fid = conn.execute(
                """INSERT INTO feedback (product_id, external_id, content_hash, feedback_text,
                       source, created_at, customer_segment, product_area)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'automations')""",
                (product_id, f"T-{i}", f"hash-{i}", text, source, f"2026-11-{10 + i:02d}T09:00:00", segment),
            ).lastrowid
            conn.execute(
                """INSERT INTO classifications (feedback_id, product_id, primary_category,
                       sentiment, severity, confidence, classification_status)
                   VALUES (?, ?, 'usability_issue', 'negative', ?, 0.9, 'active')""",
                (fid, product_id, severity),
            )
            conn.execute(
                """INSERT INTO cluster_feedback (cluster_id, feedback_id, similarity_score, is_representative)
                   VALUES (?, ?, ?, ?)""",
                (cluster_id, fid, 0.9 - i * 0.05, i == 0),
            )
            feedback_ids.append(fid)
        conn.commit()

    yield {
        "db_path": db_path,
        "product_id": product_id,
        "cluster_id": cluster_id,
        "feedback_ids": feedback_ids,
        "feedback_text": {fid: row[0] for fid, row in zip(feedback_ids, SEEDED_FEEDBACK)},
    }


@pytest.fixture
def scored_db(seeded_db):
    """seeded_db plus a scored opportunity for the cluster (via ScoringService)."""
    from productsignal.scoring.service import ScoringService

    result = ScoringService().score_all_clusters(seeded_db["product_id"])
    assert not result.errors, result.errors
    assert result.opportunity_ids, "scoring produced no opportunity"
    return {**seeded_db, "opportunity_id": result.opportunity_ids[0]}
