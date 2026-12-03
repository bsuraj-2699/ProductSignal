"""
Database connection management for ProductSignal.

Provides safe connection handling, foreign key enforcement,
and database initialization.
"""

import sqlite3
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Generator

from .._paths import get_project_root, get_default_db_path

# Phase 3.1 classification columns. Applied idempotently to databases created
# before this phase; fresh installations get them from schema.sql directly.
# Note: ALTER TABLE cannot add CHECK constraints, so on migrated databases the
# classification_status values are enforced by the repository layer and the
# migration itself; the CHECK exists only on fresh installs.
_CLASSIFICATION_MIGRATION_COLUMNS = [
    ("evidence_quotes", "ALTER TABLE classifications ADD COLUMN evidence_quotes TEXT"),
    ("classification_reasoning", "ALTER TABLE classifications ADD COLUMN classification_reasoning TEXT"),
    ("mentioned_feature", "ALTER TABLE classifications ADD COLUMN mentioned_feature TEXT"),
    ("is_actionable", "ALTER TABLE classifications ADD COLUMN is_actionable BOOLEAN"),
    (
        "classification_status",
        "ALTER TABLE classifications ADD COLUMN classification_status TEXT NOT NULL DEFAULT 'active'",
    ),
    ("model_name", "ALTER TABLE classifications ADD COLUMN model_name TEXT"),
    ("prompt_version", "ALTER TABLE classifications ADD COLUMN prompt_version TEXT"),
    ("error_note", "ALTER TABLE classifications ADD COLUMN error_note TEXT"),
]

# Phase 3.2 brief review columns. Applied idempotently.
_BRIEF_MIGRATION_COLUMNS = [
    ("version_history", "ALTER TABLE briefs ADD COLUMN version_history TEXT"),
    ("generation_metadata", "ALTER TABLE briefs ADD COLUMN generation_metadata TEXT"),
]

# Phase 3.2 experiments table (spec 009). Used to rebuild pre-3.2 tables.
_EXPERIMENTS_TABLE_DDL = """
CREATE TABLE {name} (
    experiment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL,
    opportunity_brief_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'archived')),
    problem_statement TEXT,
    hypothesis_statement TEXT,
    target_segment TEXT,
    primary_metric TEXT,
    secondary_metrics TEXT,
    test_approach TEXT,
    guardrails TEXT,
    evidence_references TEXT,
    version_history TEXT,
    actual_results TEXT,
    generation_metadata TEXT,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id) ON DELETE CASCADE,
    FOREIGN KEY (opportunity_brief_id) REFERENCES briefs(brief_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
)
"""

_PRDS_TABLE_DDL = """
CREATE TABLE {name} (
    prd_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_brief_id INTEGER NOT NULL,
    experiment_id INTEGER,
    opportunity_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'reviewed', 'approved', 'archived')),
    problem_statement TEXT,
    product_context TEXT,
    user_personas TEXT,
    goals_and_non_goals TEXT,
    user_stories TEXT,
    functional_requirements TEXT,
    acceptance_criteria TEXT,
    success_metrics TEXT,
    risks_and_dependencies TEXT,
    open_questions TEXT,
    evidence_references TEXT,
    version_history TEXT,
    generation_metadata TEXT,
    generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (opportunity_brief_id) REFERENCES briefs(brief_id) ON DELETE CASCADE,
    FOREIGN KEY (experiment_id) REFERENCES experiments(experiment_id) ON DELETE SET NULL,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
)
"""

_PRDS_POST_MIGRATION_SQL = """
CREATE INDEX IF NOT EXISTS idx_prds_experiment_id ON prds(experiment_id);
CREATE INDEX IF NOT EXISTS idx_prds_brief_id ON prds(opportunity_brief_id);
CREATE INDEX IF NOT EXISTS idx_prds_product_id ON prds(product_id);
CREATE INDEX IF NOT EXISTS idx_prds_status ON prds(status);
CREATE TRIGGER IF NOT EXISTS update_prds_timestamp
AFTER UPDATE ON prds
BEGIN
    UPDATE prds SET updated_at = CURRENT_TIMESTAMP WHERE prd_id = NEW.prd_id;
END;
"""

_EXPERIMENTS_POST_MIGRATION_SQL = """
CREATE INDEX IF NOT EXISTS idx_experiments_opportunity_id ON experiments(opportunity_id);
CREATE INDEX IF NOT EXISTS idx_experiments_brief_id ON experiments(opportunity_brief_id);
CREATE INDEX IF NOT EXISTS idx_experiments_product_id ON experiments(product_id);
CREATE INDEX IF NOT EXISTS idx_experiments_status ON experiments(status);
CREATE TRIGGER IF NOT EXISTS update_experiments_timestamp
AFTER UPDATE ON experiments
BEGIN
    UPDATE experiments SET updated_at = CURRENT_TIMESTAMP WHERE experiment_id = NEW.experiment_id;
END;
"""

_UQ_CLASSIFICATIONS_ACTIVE = "uq_classifications_active"


def get_database_path() -> Path:
    """Get the database path from environment or use default."""
    db_path = os.environ.get("PRODUCTSIGNAL_DB_PATH")
    if db_path:
        return Path(db_path)
    return get_default_db_path()


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    """
    Get a database connection with proper configuration.

    Args:
        db_path: Optional custom database path. Uses default if not provided.

    Yields:
        Configured sqlite3.Connection with foreign keys enabled and WAL mode.

    Example:
        with get_connection() as conn:
            cursor = conn.execute("SELECT * FROM products")
            rows = cursor.fetchall()
    """
    path = db_path or get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    try:
        # Enable foreign key constraints
        conn.execute("PRAGMA foreign_keys = ON")
        # Enable WAL mode for better concurrency
        conn.execute("PRAGMA journal_mode = WAL")
        # Return rows as dictionaries
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        conn.close()


def initialize_database(db_path: Optional[Path] = None) -> None:
    """
    Initialize the database by executing the schema and applying migrations.

    Fresh installations get the complete schema from schema.sql. Databases
    created before Phase 3.1 are brought up to date idempotently by
    _migrate_classification_schema (CREATE TABLE IF NOT EXISTS cannot add
    columns to existing tables).

    Args:
        db_path: Optional custom database path. Uses default if not provided.

    Raises:
        sqlite3.Error: If database initialization fails.
        RuntimeError: If the classification schema migration fails. The
            migration's explicit transaction is rolled back before the error
            is raised; schema objects created by the schema.sql executescript
            beforehand (e.g. new tables) persist.
    """
    path = db_path or get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    schema_path = Path(__file__).parent / "schema.sql"
    if not schema_path.exists():
        raise FileNotFoundError(f"Schema file not found at {schema_path}")

    with get_connection(path) as conn:
        schema_sql = schema_path.read_text(encoding="utf-8")
        # executescript() autocommits each statement individually (verified: a
        # mid-script failure leaves earlier statements persisted), so the
        # migration below must not rely on this call for atomicity.
        conn.executescript(schema_sql)
        conn.commit()
        _migrate_classification_schema(conn)
        _migrate_experiment_schema(conn)


def _migrate_classification_schema(conn: sqlite3.Connection) -> None:
    """
    Bring the classifications schema up to the Phase 3.1 shape, idempotently.

    Ordering matters:
      1. Add missing classification columns first.
      2. Only then create the partial unique index that enforces at most one
         active classification per feedback. If the index is absent for any
         reason, duplicate ACTIVE rows are deduplicated first (the active row
         with the greatest classification_id per feedback stays active, other
         duplicate active rows become superseded; rows already superseded are
         never reactivated and nothing is deleted) so index creation cannot
         fail.

    Scope of atomicity: the steps below run in one explicit transaction and
    roll back completely on failure. Changes made earlier by the schema.sql
    executescript (e.g. newly created tables) are NOT part of this transaction
    and persist regardless.
    """
    try:
        conn.execute("BEGIN IMMEDIATE")

        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(classifications)").fetchall()
        }
        if not columns:
            raise sqlite3.OperationalError(
                "classifications table is missing; schema.sql did not apply"
            )

        for column_name, alter_sql in _CLASSIFICATION_MIGRATION_COLUMNS:
            if column_name not in columns:
                conn.execute(alter_sql)

        index_exists = conn.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type = 'index' AND name = ? AND tbl_name = 'classifications'",
            (_UQ_CLASSIFICATIONS_ACTIVE,),
        ).fetchone()

        if not index_exists:
            # Resolve duplicate ACTIVE rows only: among currently-active rows
            # for the same feedback, keep the greatest classification_id active
            # and demote the rest. Rows already marked superseded are never
            # touched, so no historical classification is reactivated, and no
            # row is deleted.
            conn.execute(
                """
                UPDATE classifications
                SET classification_status = 'superseded'
                WHERE classification_status = 'active'
                  AND classification_id NOT IN (
                      SELECT MAX(classification_id) FROM classifications
                      WHERE classification_status = 'active'
                      GROUP BY feedback_id
                  )
                """
            )
            conn.execute(
                f"CREATE UNIQUE INDEX {_UQ_CLASSIFICATIONS_ACTIVE} "
                "ON classifications(feedback_id) WHERE classification_status = 'active'"
            )

        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise RuntimeError(
            f"Classification schema migration failed and was rolled back: {exc}"
        ) from exc


def _migrate_experiment_schema(conn: sqlite3.Connection) -> None:
    """
    Bring briefs, experiments and prds up to the Phase 3.2/3.3 shape.

    briefs gains review columns via ALTER TABLE. The pre-3.2 experiments table
    has incompatible columns and a status CHECK constraint SQLite cannot alter,
    so it is rebuilt following SQLite's documented table-rebuild procedure.
    Existing rows cannot be mapped onto the new workflow; if any exist they are
    copied to `experiments_legacy` before the old table is dropped.
    """
    try:
        conn.execute("BEGIN IMMEDIATE")
        brief_columns = {row["name"] for row in conn.execute("PRAGMA table_info(briefs)")}
        for column_name, alter_sql in _BRIEF_MIGRATION_COLUMNS:
            if brief_columns and column_name not in brief_columns:
                conn.execute(alter_sql)
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise RuntimeError(f"Brief schema migration failed and was rolled back: {exc}") from exc

    _rebuild_table_if_missing_column(
        conn, "experiments", "hypothesis_statement", _EXPERIMENTS_TABLE_DDL, fk_check=("experiments", "prds")
    )
    _rebuild_table_if_missing_column(
        conn, "prds", "opportunity_brief_id", _PRDS_TABLE_DDL, fk_check=("prds",)
    )

    conn.executescript(_EXPERIMENTS_POST_MIGRATION_SQL)
    conn.executescript(_PRDS_POST_MIGRATION_SQL)
    conn.commit()


def _rebuild_table_if_missing_column(
    conn: sqlite3.Connection,
    table: str,
    marker_column: str,
    ddl: str,
    fk_check: tuple,
) -> None:
    """
    Rebuild `table` from `ddl` when it exists but lacks `marker_column`.

    Follows SQLite's documented table-rebuild procedure (needed to change
    CHECK/NOT NULL constraints). Existing rows cannot be mapped onto the new
    shape; if any exist they are copied to `<table>_legacy` first.
    """
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if not columns or marker_column in columns:
        return
    # Foreign key enforcement must be off while the table is swapped, and
    # the pragma is a no-op inside a transaction.
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
            conn.execute(f"DROP TABLE IF EXISTS {table}_legacy")
            conn.execute(f"CREATE TABLE {table}_legacy AS SELECT * FROM {table}")
        conn.execute(ddl.format(name=f"{table}_new"))
        conn.execute(f"DROP TABLE {table}")
        conn.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
        violations = [v for t in fk_check for v in conn.execute(f"PRAGMA foreign_key_check({t})").fetchall()]
        if violations:
            raise sqlite3.IntegrityError(f"foreign key violations after rebuild: {violations[:5]}")
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise RuntimeError(f"{table} schema migration failed and was rolled back: {exc}") from exc
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def check_database_health(db_path: Optional[Path] = None) -> dict:
    """
    Check database health and return status information.

    Args:
        db_path: Optional custom database path.

    Returns:
        Dictionary with health check results.
    """
    path = db_path or get_database_path()

    if not path.exists():
        return {"status": "not_found", "path": str(path)}

    try:
        with get_connection(path) as conn:
            # Check foreign keys are enabled
            fk_result = conn.execute("PRAGMA foreign_keys").fetchone()
            foreign_keys_enabled = fk_result[0] == 1 if fk_result else False

            # Check WAL mode
            wal_result = conn.execute("PRAGMA journal_mode").fetchone()
            wal_mode = wal_result[0].lower() == "wal" if wal_result else False

            # Count tables
            tables_result = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            tables = [row[0] for row in tables_result]

            # Verify expected tables exist
            expected_tables = {
                "products", "feedback", "classifications", "classification_attempts",
                "clusters", "cluster_feedback", "opportunities", "opportunity_evidence",
                "briefs", "experiments", "prds"
            }
            missing_tables = expected_tables - set(tables)

            return {
                "status": "healthy" if not missing_tables else "incomplete",
                "path": str(path),
                "foreign_keys_enabled": foreign_keys_enabled,
                "wal_mode": wal_mode,
                "tables": tables,
                "missing_tables": list(missing_tables),
                "table_count": len(tables)
            }
    except sqlite3.Error as e:
        return {"status": "error", "path": str(path), "error": str(e)}


def execute_query(
    query: str,
    params: tuple = (),
    db_path: Optional[Path] = None,
    fetch: str = "all"
) -> list:
    """
    Execute a parameterized query safely.

    Args:
        query: SQL query with placeholders (?)
        params: Query parameters
        db_path: Optional custom database path
        fetch: "all", "one", or "none"

    Returns:
        Query results as list of sqlite3.Row objects
    """
    with get_connection(db_path) as conn:
        cursor = conn.execute(query, params)
        if fetch == "all":
            return cursor.fetchall()
        elif fetch == "one":
            return cursor.fetchone()
        return []


def execute_write(
    query: str,
    params: tuple = (),
    db_path: Optional[Path] = None
) -> int:
    """
    Execute a write query (INSERT, UPDATE, DELETE) and return lastrowid.

    Args:
        query: SQL query with placeholders (?)
        params: Query parameters
        db_path: Optional custom database path

    Returns:
        Last inserted row ID
    """
    with get_connection(db_path) as conn:
        cursor = conn.execute(query, params)
        conn.commit()
        return cursor.lastrowid