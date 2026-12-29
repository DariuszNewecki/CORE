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


import pytest


@pytest.mark.asyncio
# ID: b2368f1d-670c-43e5-a1c0-36f79ca08d70
async def test_MemoryRepository_delete_old_reflections():
    from shared.infrastructure.repositories.memory_repository import MemoryRepository

    session = MagicMock()
    result = MagicMock()
    result.rowcount = 3
    session.execute = AsyncMock(return_value=result)

    repo = MemoryRepository(session=session)
    cutoff = datetime(2024, 1, 1)

    count = await repo.delete_old_reflections(cutoff, min_confidence=0.5)

    assert count == 3
    session.execute.assert_awaited_once()
    args = session.execute.await_args.args
    kwargs = session.execute.await_args.kwargs
    params = kwargs.get("parameters", args[1] if len(args) > 1 else None)
    assert params["cutoff"] == cutoff
    assert params["min_conf"] == 0.5


import asyncio
from datetime import UTC


# ID: 1bf9bc09-fd4c-4c2d-ade0-e2fc5162d044
def test_MemoryRepository_count_episodes_older_than():
    session = MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 7
    session.execute = AsyncMock(return_value=mock_result)

    repo = MemoryRepository(session)
    cutoff = datetime(2024, 1, 1, tzinfo=UTC)

    count = asyncio.run(repo.count_episodes_older_than(cutoff))

    assert count == 7
    session.execute.assert_awaited_once()
    args = session.execute.call_args[0]
    assert args[1] == {"cutoff": cutoff}


import pytest


@pytest.mark.asyncio
# ID: c41fcc95-ef69-49d5-9558-096061d87c64
async def test_MemoryRepository_count_reflections_older_than():
    session = MagicMock()
    result = MagicMock()
    result.scalar_one.return_value = 7
    session.execute = AsyncMock(return_value=result)

    repo = MemoryRepository(session)
    cutoff = datetime.utcnow() - timedelta(days=30)

    count = await repo.count_reflections_older_than(cutoff, min_confidence=0.5)

    assert count == 7
    session.execute.assert_awaited_once()
    args, _ = session.execute.await_args
    assert args[1]["cutoff"] == cutoff
    assert args[1]["min_conf"] == 0.5
    assert "recent_cutoff" in args[1]
