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


from unittest.mock import AsyncMock, MagicMock


# ID: 7a6b923d-d933-4165-bb2d-0eb9e6aa6c33
async def test_get_session():
    from shared.infrastructure.database.session_manager import get_session

    mock_session = MagicMock()
    mock_session.close = AsyncMock()
    mock_state = MagicMock()
    mock_state.session_factory = MagicMock(return_value=mock_session)

    with patch(
        "shared.infrastructure.database.session_manager._get_state",
        return_value=mock_state,
    ):
        async with get_session() as session:
            assert session is mock_session
            mock_state.session_factory.assert_called_once()

        mock_session.close.assert_awaited_once()
