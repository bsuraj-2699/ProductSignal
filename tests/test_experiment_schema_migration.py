"""
Tests for the Phase 3.2 experiments/briefs schema migration.

The original schema.sql shipped an `experiments` table whose columns and
status values (brief_id, hypothesis, guardrail_metrics, proposed/designed/…)
do not match spec 009. SQLite cannot alter CHECK constraints or rename
columns compatibly, so the table is rebuilt; any pre-existing rows are
preserved in `experiments_legacy` rather than dropped.
"""

import sqlite3

from productsignal.db.connection import get_connection, initialize_database

SPEC_EXPERIMENT_COLUMNS = {
    "experiment_id", "opportunity_id", "opportunity_brief_id", "product_id", "status",
    "problem_statement", "hypothesis_statement", "target_segment", "primary_metric",
    "secondary_metrics", "test_approach", "guardrails", "evidence_references",
    "version_history", "actual_results", "generation_metadata",
    "generated_at", "updated_at",
}

LEGACY_EXPERIMENTS_DDL = """
CREATE TABLE experiments (
    experiment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brief_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    hypothesis TEXT,
    target_segment TEXT,
    primary_metric TEXT,
    secondary_metrics TEXT,
    test_approach TEXT,
    guardrail_metrics TEXT,
    status TEXT DEFAULT 'proposed' CHECK (status IN ('proposed', 'designed', 'running', 'completed', 'archived')),
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE briefs (
    brief_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    status TEXT DEFAULT 'draft'
);
"""


def _columns(conn, table):
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def test_fresh_database_has_spec_schema(tmp_path):
    db = tmp_path / "fresh.db"
    initialize_database(db)
    with get_connection(db) as conn:
        assert _columns(conn, "experiments") == SPEC_EXPERIMENT_COLUMNS
        assert {"version_history", "generation_metadata"} <= _columns(conn, "briefs")


def test_legacy_table_is_rebuilt_and_rows_preserved(tmp_path):
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.executescript(LEGACY_EXPERIMENTS_DDL)
    conn.execute(
        "INSERT INTO experiments (brief_id, product_id, hypothesis, status) VALUES (1, 1, 'old', 'running')"
    )
    conn.commit()
    conn.close()

    initialize_database(db)

    with get_connection(db) as conn:
        assert _columns(conn, "experiments") == SPEC_EXPERIMENT_COLUMNS
        assert conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] == 0
        legacy = conn.execute("SELECT hypothesis, status FROM experiments_legacy").fetchall()
        assert [tuple(r) for r in legacy] == [("old", "running")]
        assert "version_history" in _columns(conn, "briefs")


def test_empty_legacy_table_leaves_no_legacy_copy(tmp_path):
    db = tmp_path / "legacy_empty.db"
    conn = sqlite3.connect(db)
    conn.executescript(LEGACY_EXPERIMENTS_DDL)
    conn.close()

    initialize_database(db)

    with get_connection(db) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "experiments_legacy" not in tables


def test_migration_is_idempotent(tmp_path):
    db = tmp_path / "twice.db"
    initialize_database(db)
    initialize_database(db)
    with get_connection(db) as conn:
        assert _columns(conn, "experiments") == SPEC_EXPERIMENT_COLUMNS


def test_status_constraint_uses_review_workflow(tmp_path):
    db = tmp_path / "status.db"
    initialize_database(db)
    with get_connection(db) as conn:
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='experiments'"
        ).fetchone()[0]
    assert "'draft', 'reviewed', 'approved', 'archived'" in sql


def test_prds_foreign_key_still_targets_experiments(tmp_path):
    db = tmp_path / "fk.db"
    conn = sqlite3.connect(db)
    conn.executescript(LEGACY_EXPERIMENTS_DDL)
    conn.close()
    initialize_database(db)
    with get_connection(db) as conn:
        targets = {row["table"] for row in conn.execute("PRAGMA foreign_key_list(prds)")}
    assert "experiments" in targets


# ------------------------------------------------------------------ prds (3.3)

SPEC_PRD_COLUMNS = {
    "prd_id", "opportunity_brief_id", "experiment_id", "opportunity_id", "product_id", "status",
    "problem_statement", "product_context", "user_personas", "goals_and_non_goals", "user_stories",
    "functional_requirements", "acceptance_criteria", "success_metrics", "risks_and_dependencies",
    "open_questions", "evidence_references", "version_history", "generation_metadata",
    "generated_at", "updated_at",
}

LEGACY_PRDS_DDL = """
CREATE TABLE prds (
    prd_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    problem_statement TEXT,
    status TEXT DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'exported', 'archived'))
);
"""


def test_fresh_database_has_prd_schema(tmp_path):
    db = tmp_path / "fresh_prd.db"
    initialize_database(db)
    with get_connection(db) as conn:
        assert _columns(conn, "prds") == SPEC_PRD_COLUMNS
        experiment_fk = [r for r in conn.execute("PRAGMA foreign_key_list(prds)") if r["table"] == "experiments"]
        assert experiment_fk and experiment_fk[0]["on_delete"] == "SET NULL"


def test_legacy_prds_rebuilt_and_rows_preserved(tmp_path):
    db = tmp_path / "legacy_prd.db"
    conn = sqlite3.connect(db)
    conn.executescript(LEGACY_EXPERIMENTS_DDL + LEGACY_PRDS_DDL)
    conn.execute("INSERT INTO prds (experiment_id, product_id, problem_statement, status) VALUES (1, 1, 'old', 'exported')")
    conn.commit()
    conn.close()

    initialize_database(db)
    initialize_database(db)  # idempotent

    with get_connection(db) as conn:
        assert _columns(conn, "prds") == SPEC_PRD_COLUMNS
        assert conn.execute("SELECT COUNT(*) FROM prds").fetchone()[0] == 0
        assert [tuple(r) for r in conn.execute("SELECT problem_statement, status FROM prds_legacy")] == [("old", "exported")]
