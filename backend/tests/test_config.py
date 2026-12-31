import pytest
from backend.app.core.config import Settings


def test_settings_defaults():
    settings = Settings()
    assert settings.APP_NAME == "InfraMind"
    assert settings.API_V1_STR == "/api"
    assert isinstance(settings.CORS_ORIGINS, list)
    assert len(settings.CORS_ORIGINS) > 0


def test_settings_cors_parsing():
    # Test comma-separated string
    settings = Settings(CORS_ORIGINS="http://localhost:3000, http://example.com")
    assert settings.CORS_ORIGINS == ["http://localhost:3000", "http://example.com"]

    # Test JSON-encoded array string
    settings_json = Settings(CORS_ORIGINS='["http://localhost:8080"]')
    assert settings_json.CORS_ORIGINS == ["http://localhost:8080"]


def test_is_production_flag():
    dev_settings = Settings(APP_ENV="development")
    assert dev_settings.is_production is False

    prod_settings = Settings(APP_ENV="production")
    assert prod_settings.is_production is True
