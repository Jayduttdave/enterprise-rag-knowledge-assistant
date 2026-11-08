"""Unit tests for application configuration and settings."""

from app.core.config import Settings


def test_settings_default_values():
    """Verify default configuration attributes and properties."""
    settings = Settings(ENVIRONMENT="development")
    assert settings.APP_NAME == "Enterprise RAG Knowledge Assistant"
    assert settings.PORT == 8000
    assert settings.API_V1_PREFIX == "/api/v1"
    assert not settings.is_testing
    assert not settings.is_production
    assert "pdf" in settings.ALLOWED_EXTENSIONS
    assert settings.EMBEDDING_DIMENSION == 384


def test_settings_test_environment():
    """Verify is_testing property flags test environment accurately."""
    settings = Settings(ENVIRONMENT="test")
    assert settings.is_testing is True
    assert settings.is_production is False


def test_settings_cors_origins_parsing():
    """Verify CORS origins string or list parsing."""
    settings = Settings(CORS_ORIGINS='["http://localhost:3000", "http://example.com"]')
    assert len(settings.CORS_ORIGINS) == 2
    assert "http://localhost:3000" in settings.CORS_ORIGINS
    assert "http://example.com" in settings.CORS_ORIGINS

    # Comma-separated string parsing
    settings_csv = Settings(CORS_ORIGINS="http://localhost:3000, http://test.org")
    assert len(settings_csv.CORS_ORIGINS) == 2
    assert "http://test.org" in settings_csv.CORS_ORIGINS

