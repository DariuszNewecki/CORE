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
