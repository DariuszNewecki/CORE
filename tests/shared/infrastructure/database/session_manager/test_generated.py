from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.database.session_manager import database_is_configured


# ID: 5bc4a171-03dc-4b75-af0d-c4df9b1e57cb
def test_database_is_configured(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    with patch(
        "shared.infrastructure.database.session_manager.settings"
    ) as mock_settings:
        mock_settings.DATABASE_URL = "postgresql://user:pass@localhost:5432/db"
        assert database_is_configured() is True
