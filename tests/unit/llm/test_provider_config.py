"""
Tests for ProviderConfig model.
"""

import pytest
from pydantic import ValidationError

from productsignal.config import ProviderConfig, load_vibe_config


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
    import importlib.util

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


class TestProviderConfig:
    """Tests for LLM provider configuration (Phase 3.1.3)."""

    @pytest.mark.parametrize("provider_name", ["gemini", "anthropic", "openai"])
    def test_provider_config_valid(self, provider_name):
        """Valid provider configuration is accepted."""
        config = ProviderConfig(
            name=provider_name,
            model="test-model",
            base_url="https://api.example.com/v1",
            timeout_seconds=30.0,
            api_key_env="TEST_API_KEY",
        )
        assert config.name == provider_name
        assert config.model == "test-model"
        assert config.base_url == "https://api.example.com/v1"
        assert config.timeout_seconds == 30.0
        assert config.api_key_env == "TEST_API_KEY"

    def test_provider_config_with_custom_model(self):
        """Provider accepts custom model names."""
        config = ProviderConfig(
            name="gemini",
            model="custom-model",
            base_url="https://api.example.com/v1",
            timeout_seconds=60.0,
        )
        assert config.model == "custom-model"
        assert config.timeout_seconds == 60.0

    def test_provider_config_defaults(self):
        """Provider uses default values when not specified."""
        config = ProviderConfig(
            name="gemini",
            model="test-model",
            base_url="https://api.example.com/v1",
        )
        assert config.timeout_seconds == 30.0
        assert config.api_key_env == "GEMINI_API_KEY"

    def test_provider_config_invalid_base_url(self):
        """Invalid base URL is rejected."""
        with pytest.raises(ValidationError, match="base_url must be an http:// or https:// URL"):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="invalid-url",
            )

    def test_provider_config_invalid_timeout(self):
        """Test that invalid timeout is rejected."""
        with pytest.raises(ValidationError, match="greater_than"):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="https://api.example.com/v1",
                timeout_seconds=0,
            )

    def test_provider_config_invalid_timeout_too_large(self):
        """Test that timeout > 300 is rejected."""
        with pytest.raises(ValidationError, match="less_than_equal"):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="https://api.example.com/v1",
                timeout_seconds=301,
            )

    def test_provider_config_empty_model(self):
        """Test that empty model name is rejected."""
        with pytest.raises(ValidationError, match="String should have at least 1 character"):
            ProviderConfig(
                name="gemini",
                model="",
                base_url="https://api.example.com/v1",
            )

    def test_provider_config_empty_base_url(self):
        """Test that empty base URL is rejected."""
        with pytest.raises(ValidationError, match="base_url must be an http:// or https:// URL"):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="",
            )

    def test_provider_config_missing_api_key_env(self):
        """Test that empty api_key_env is rejected."""
        with pytest.raises(ValidationError, match="String should have at least 1 character"):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="https://api.example.com/v1",
                api_key_env="",
            )

    def test_provider_config_invalid_name(self):
        """Test that invalid provider name is rejected."""
        with pytest.raises(ValidationError):
            ProviderConfig(
                name="invalid",
                model="test-model",
                base_url="https://api.example.com/v1",
            )

    def test_fake_provider_still_works(self):
        """Fake provider configuration still works."""
        config = ProviderConfig(
            name="fake",
            model="fake-model",
        )
        assert config.name == "fake"
        assert config.model == "fake-model"

    def test_provider_config_extra_fields_rejected(self):
        """Extra fields are rejected due to extra='forbid'."""
        with pytest.raises(ValidationError):
            ProviderConfig(
                name="gemini",
                model="test-model",
                base_url="https://api.example.com/v1",
                extra_field="not_allowed",
            )

    def test_api_key_env_defaults(self):
        """Providers default to their respective API key env vars."""
        gemini_config = ProviderConfig(
            name="gemini",
            model="test-model",
            base_url="https://api.example.com/v1",
        )
        assert gemini_config.api_key_env == "GEMINI_API_KEY"

        anthropic_config = ProviderConfig(
            name="anthropic",
            model="test-model",
            base_url="https://api.example.com/v1",
        )
        assert anthropic_config.api_key_env == "ANTHROPIC_API_KEY"

        openai_config = ProviderConfig(
            name="openai",
            model="test-model",
            base_url="https://api.example.com/v1",
        )
        assert openai_config.api_key_env == "OPENAI_API_KEY"