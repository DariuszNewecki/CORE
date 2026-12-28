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
