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


import asyncio

import pytest

from shared.infrastructure.database.session_manager import get_db_session


# ID: 2817a3a3-7dff-4899-b18e-da9ffbaf4009
def test_get_db_session():
    mock_session = MagicMock()

    class _Ctx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    with patch(
        "shared.infrastructure.database.session_manager.get_session",
        return_value=_Ctx(),
    ):

        async def _run():
            agen = get_db_session()
            session = await agen.__anext__()
            assert session is mock_session
            with pytest.raises(StopAsyncIteration):
                await agen.__anext__()

        asyncio.run(_run())


from shared.infrastructure.database.session_manager import dispose_engine


# ID: c9e97788-0d0f-469e-a347-de1e04eb9144
def test_dispose_engine():
    # ID: d41cfe51-6f0b-4de9-af52-57ac91e3f686
    async def run() -> None:
        loop = asyncio.get_running_loop()
        fake_engine = MagicMock()
        fake_engine.dispose = AsyncMock()
        state = MagicMock()
        state.engine = fake_engine

        import shared.infrastructure.database.session_manager as sm

        sm._DB_BY_LOOP[loop] = state
        try:
            await dispose_engine()
        finally:
            sm._DB_BY_LOOP.pop(loop, None)

        fake_engine.dispose.assert_awaited_once()

    asyncio.run(run())


from shared.infrastructure.database.session_manager import (
    dispose_all_engines_for_current_loop_only,
)


# ID: 694b28ac-14e6-4ee3-ab1b-b200fd84d23e
def test_dispose_all_engines_for_current_loop_only():
    async def _run():
        with patch(
            "shared.infrastructure.database.session_manager.dispose_engine",
            new_callable=AsyncMock,
        ) as mock_dispose:
            await dispose_all_engines_for_current_loop_only()
            mock_dispose.assert_awaited_once()

    asyncio.run(_run())
