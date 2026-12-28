from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from shared.infrastructure.repositories.task_repository import TaskRepository


# ID: 2fed2bce-ebe7-4197-ba6c-b2bae6f9b488
def test_TaskRepository():
    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()

    repo = TaskRepository(session)

    async def _run():
        new_task = await repo.create(intent="build", assigned_role="Engineer")
        session.add.assert_called_once_with(new_task)
        session.commit.assert_awaited_once()
        session.refresh.assert_awaited_once_with(new_task)

        result = MagicMock()
        result.scalar_one_or_none.return_value = new_task
        session.execute.return_value = result

        fetched = await repo.get_by_id(new_task.id)
        assert fetched is new_task

    import asyncio

    asyncio.run(_run())


# ID: 08d1bda5-345a-4e94-961f-f24f6814f548
async def test_TaskRepository_create():
    mock_session = MagicMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    repo = TaskRepository(session=mock_session)

    created_task = await repo.create(
        intent="test intent", assigned_role="developer", status="planning"
    )

    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited_once()
    mock_session.refresh.assert_awaited_once()
    assert created_task.intent == "test intent"
    assert created_task.assigned_role == "developer"
    assert created_task.status == "planning"
