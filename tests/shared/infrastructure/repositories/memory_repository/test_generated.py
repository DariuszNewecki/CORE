from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.infrastructure.repositories.memory_repository import MemoryRepository


@pytest.mark.asyncio
# ID: 5efe9338-cefc-4197-95e3-8ad0f72b0a2a
async def test_MemoryRepository():
    session = MagicMock()
    delete_result = MagicMock(rowcount=5)
    count_result = MagicMock()
    count_result.scalar_one.return_value = 7
    session.execute = AsyncMock(
        side_effect=[delete_result, delete_result, count_result]
    )

    repo = MemoryRepository(session)
    cutoff = datetime.utcnow() - timedelta(days=30)

    deleted_episodes = await repo.delete_old_episodes(cutoff)
    assert deleted_episodes == 5
    assert session.execute.await_count == 2

    count = await repo.count_episodes_older_than(cutoff)
    assert count == 7
    assert session.execute.await_count == 3


from types import SimpleNamespace


# ID: 57a0c19e-1867-4fb5-8059-e6e398fb945c
async def test_MemoryRepository_delete_old_episodes():
    session = AsyncMock()
    decisions_result = SimpleNamespace(rowcount=3)
    episodes_result = SimpleNamespace(rowcount=2)
    session.execute = AsyncMock(side_effect=[decisions_result, episodes_result])

    repo = MemoryRepository(session=session)
    cutoff = datetime(2024, 1, 1)

    deleted = await repo.delete_old_episodes(cutoff)

    assert deleted == 2
    assert session.execute.await_count == 2
    for call in session.execute.await_args_list:
        assert call.args[1] == {"cutoff": cutoff}
    session.commit.assert_not_awaited()
