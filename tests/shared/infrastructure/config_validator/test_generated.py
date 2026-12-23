from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.config_validator import ConfigValidator


# ID: 47e96454-d607-4b84-bf89-02ddcb05496c
def test_ConfigValidator():
    mock_settings = MagicMock()
    mock_settings.DATABASE_URL = "postgresql+asyncpg://user:pass@localhost/db"
    mock_settings.QDRANT_URL = "http://localhost:6333"
    mock_settings.CORE_MASTER_KEY = "a" * 32
    mock_settings.LOG_LEVEL = "INFO"

    with patch(
        "shared.infrastructure.config_validator.settings",
        mock_settings,
    ):
        validator = ConfigValidator()
        result = validator.validate_env()

    assert result.ok is True
    assert result.errors == []




# ID: 82334247-58ca-4aca-9abf-e4b35cc24c33
def test_ConfigValidator_validate_env():
    validator = ConfigValidator()

    class _FakeSettings:
        pass

    good_values = {
        "DATABASE_URL": "postgresql+asyncpg://user:pass@host:5432/db",
        "QDRANT_URL": "http://localhost:6333",
        "CORE_MASTER_KEY": "A" * 44,
        "LOG_LEVEL": "INFO",
    }

    fake_settings = _FakeSettings()
    for key in validator.SCHEMA:
        setattr(fake_settings, key, good_values.get(key, "abc123"))

    with patch("shared.infrastructure.config_validator.settings", fake_settings):
        result = validator.validate_env()

    assert result.ok is True
    assert result.errors == []
    assert result.metadata == {"source": ".env"}
