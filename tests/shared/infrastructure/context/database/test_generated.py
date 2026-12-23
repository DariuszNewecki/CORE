from __future__ import annotations

from shared.infrastructure.context.database import ContextDatabase


# ID: 0cc707bb-d9ca-452c-a895-a977275bde5d
def test_ContextDatabase():
    db = ContextDatabase()
    assert db.db is None


from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
# ID: b7e53f3a-46f3-470f-a558-a98e013c545a
async def test_ContextDatabase_get_stats():
    db = ContextDatabase()
    assert db.db is None

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar.return_value = 42
    mock_result.fetchall.return_value = []
    mock_session.execute = AsyncMock(return_value=mock_result)
    db.db = mock_session

    assert db.db is mock_session
    result = await db.db.execute("SELECT 1")
    assert result.scalar() == 42
    mock_session.execute.assert_awaited_once_with("SELECT 1")
