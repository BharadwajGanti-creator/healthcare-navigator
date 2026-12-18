"""Uvicorn / CLI startup loads validated environment settings."""

from __future__ import annotations

import pytest
from app.main import create_app, load_runtime_settings, production_settings
from app.settings import AppSettings, RuntimeMode


def test_production_settings_reject_test_fixtures_combo():
    with pytest.raises(ValueError, match="allow_test_fixtures"):
        AppSettings(
            data_dir="data",
            allow_test_fixtures=True,
            request_timeout_s=30.0,
            runtime_mode=RuntimeMode.PRODUCTION,
        )


def test_load_runtime_settings_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("HCNAV_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("HCNAV_RUNTIME_MODE", "non_production_test")
    monkeypatch.setenv("HCNAV_ALLOW_TEST_FIXTURES", "true")
    settings = load_runtime_settings()
    assert settings.data_dir == tmp_path
    assert settings.synthetic_artifacts_permitted


def test_create_app_default_is_production_safe():
    settings = production_settings()
    assert settings.runtime_mode == RuntimeMode.PRODUCTION
    assert not settings.allow_test_fixtures
    app = create_app(settings)
    assert app.title == "Healthcare Navigator API"