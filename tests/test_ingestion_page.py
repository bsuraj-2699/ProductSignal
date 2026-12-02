"""
Regression tests for the Feedback Ingestion Streamlit page (2_Feedback_Ingestion.py).

Uses streamlit.testing.v1.AppTest to execute the page against an isolated
temporary database (via PRODUCTSIGNAL_DB_PATH). These tests exist because the
module-level suite does not execute Streamlit pages and previously missed a
P0 AttributeError crash in this page.
"""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).parent.parent
PAGE_PATH = PROJECT_ROOT / "src" / "productsignal" / "app" / "pages" / "2_Feedback_Ingestion.py"
BUNDLED_DATASET = PROJECT_ROOT / "data" / "raw" / "customer_support_tickets.csv"


class FakeProduct:
    """Minimal stand-in for an active ProductContext record."""

    product_id = 1
    name = "TestSaaS"
    product_type = "service_based"
    category = "saas"
    vibe_key = "saas"


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    """Redirect the page's database to an isolated temporary file."""
    db_path = tmp_path / "page_test.db"
    monkeypatch.setenv("PRODUCTSIGNAL_DB_PATH", str(db_path))
    yield db_path


@pytest.fixture
def page_module():
    """Load the ingestion page module without executing main()."""
    spec = importlib.util.spec_from_file_location("ingestion_page_under_test", PAGE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_app():
    from streamlit.testing.v1 import AppTest

    return AppTest.from_file(str(PAGE_PATH), default_timeout=60)


def _shrink_dataset(monkeypatch):
    """Speed up full-page runs: preview only the first 20 rows of any CSV."""
    from productsignal.ingestion import csv_ingestion

    original_load = csv_ingestion.load_csv

    def fast_load(file_path):
        return original_load(file_path).head(20)

    monkeypatch.setattr(csv_ingestion, "load_csv", fast_load)


class TestPageLoads:
    """AppTest scenarios: the page must load without raising."""

    def test_no_active_product(self, isolated_db):
        """Page loads safely with no active product selected."""
        at = _make_app()
        at.run()
        assert not at.exception, f"Page raised: {[e.value for e in at.exception]}"
        assert any("No active project" in w.value for w in at.warning)

    def test_active_product(self, isolated_db, monkeypatch):
        """Page loads safely with an active product (regression for the P0 AttributeError)."""
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception, f"Page raised: {[e.value for e in at.exception]}"

    def test_active_product_rerun_stable(self, isolated_db, monkeypatch):
        """Page remains stable across reruns with an active product."""
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception
        at.run()
        assert not at.exception, f"Rerun raised: {[e.value for e in at.exception]}"

    def test_active_product_no_uploaded_file(self, isolated_db, monkeypatch):
        """With the default dataset unchecked and nothing uploaded, the page doesn't crash."""
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception

        # Uncheck "Use default Kaggle dataset" -> file_path becomes None
        checkbox = at.checkbox[0]
        checkbox.uncheck().run()
        assert not at.exception, f"Rerun raised: {[e.value for e in at.exception]}"
        # Page should remain stable (no crash)

    def test_load_failure_path_shows_error_and_no_crash(self, isolated_db, monkeypatch):
        """CSV load exceptions surface as a friendly error and do not crash."""
        import pandas as pd

        def failing_read_csv(*args, **kwargs):
            raise RuntimeError("simulated parse failure")

        monkeypatch.setattr(pd, "read_csv", failing_read_csv)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception, f"Page raised: {[e.value for e in at.exception]}"
        # Error should be displayed
        assert any("Failed to load CSV" in str(e.value) for e in at.error) or \
               any("simulated parse failure" in str(e.value) for e in at.error)


class TestSessionStatePersistence:
    """Tests for the new session-state-based CSV handling (no temp files for uploads)."""

    def test_default_dataset_persists_across_reruns(self, isolated_db, monkeypatch):
        """Selecting default dataset stores path in session state and persists across reruns."""
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception

        # Check that session state has csv_source = "default"
        assert at.session_state.get("csv_source") == "default"
        assert "csv_path" in at.session_state

        # Rerun - should still have the dataset selected
        at.run()
        assert not at.exception
        assert at.session_state.get("csv_source") == "default"

    def test_uploaded_file_session_state_initialization(self, isolated_db, monkeypatch):
        """Test that the page initializes correctly when session state has upload data.
        
        Note: AppTest doesn't persist manually-set session state across runs,
        so we test that the page initializes correctly when session state
        already contains upload data (simulating a rerun after file upload).
        """
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        
        # Simulate session state after a file upload (as would be set by file_uploader widget)
        test_csv = b"Ticket ID,Ticket Subject,Ticket Description\n1,Test,Test desc\n"
        at.session_state["csv_source"] = "upload"
        at.session_state["csv_bytes"] = b"Ticket ID,Ticket Subject,Ticket Description\n1,Test,Test desc\n"
        at.session_state["csv_filename"] = "test.csv"
        at.session_state["use_default_kaggle"] = False

        at.run()
        assert not at.exception
        # Page should initialize without error when upload data is in session state
        # (In real app, file_uploader widget would handle the upload and set this state)


class TestBundledDatasetSafety:
    """The bundled Kaggle source CSV must never be touched by cleanup."""

    def test_bundled_csv_exists_and_untouched(self, isolated_db, monkeypatch):
        before = BUNDLED_DATASET.stat().st_mtime_ns, BUNDLED_DATASET.stat().st_size
        _shrink_dataset(monkeypatch)
        at = _make_app()
        at.session_state["active_product"] = FakeProduct()
        at.run()
        assert not at.exception
        after = BUNDLED_DATASET.stat().st_mtime_ns, BUNDLED_DATASET.stat().st_size
        assert before == after, "bundled Kaggle CSV was modified or deleted"
        assert BUNDLED_DATASET.exists()