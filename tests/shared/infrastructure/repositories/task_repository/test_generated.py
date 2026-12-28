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


import uuid
from unittest.mock import patch

import pytest


@pytest.mark.asyncio
# ID: 10e1de1e-02da-46e1-a4c3-3188dfae9de7
async def test_TaskRepository_get_by_id():
    task_id = uuid.uuid4()
    expected_task = MagicMock()
    expected_task.id = task_id

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = expected_task

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    repository = TaskRepository(session=mock_session)

    with patch(
        "shared.infrastructure.repositories.task_repository.select",
        return_value=MagicMock(),
    ) as mock_select:
        result = await repository.get_by_id(task_id)

    assert result is expected_task
    mock_select.assert_called_once()
    mock_session.execute.assert_awaited_once()
    mock_result.scalar_one_or_none.assert_called_once()


from uuid import uuid4


# ID: b15ce8a4-8f03-4c78-8359-1e4408d578f8
async def test_TaskRepository_update_status():
    task_id = uuid4()
    task = MagicMock()
    task.status = "open"

    session = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    repo = TaskRepository(session)
    repo.get_by_id = AsyncMock(return_value=task)

    result = await repo.update_status(task_id, "done")

    assert result is task
    assert task.status == "done"
    repo.get_by_id.assert_awaited_once_with(task_id)
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(task)


# ID: 07d7975c-d8a5-4ea5-94a5-0a703b3247d2
async def test_TaskRepository_set_approval():
    mock_session = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    task_id = uuid.uuid4()
    mock_task = MagicMock()
    mock_task.id = task_id
    mock_task.requires_approval = False

    repo = TaskRepository(mock_session)

    with patch.object(repo, "get_by_id", new=AsyncMock(return_value=mock_task)):
        result = await repo.set_approval(task_id, True)

    assert result is mock_task
    assert mock_task.requires_approval is True
    mock_session.commit.assert_awaited_once()
    mock_session.refresh.assert_awaited_once_with(mock_task)


# ID: 840c7136-d7cd-46a7-a18c-95ef63a8f4dd
async def test_TaskRepository_list_children():
    child_one = MagicMock()
    child_two = MagicMock()

    scalars = MagicMock()
    scalars.all.return_value = [child_one, child_two]

    result = MagicMock()
    result.scalars.return_value = scalars

    session = MagicMock()
    session.execute = AsyncMock(return_value=result)

    repo = TaskRepository(session)
    parent_task_id = uuid4()

    children = await repo.list_children(parent_task_id)

    assert children == [child_one, child_two]
    session.execute.assert_awaited_once()


# ID: cac77d73-b9d0-4e98-829a-de622aad5eaa
async def test_TaskRepository_list_campaigns():
    session = MagicMock()
    task1 = MagicMock()
    task2 = MagicMock()
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = [task1, task2]
    result_mock = MagicMock()
    result_mock.scalars.return_value = scalars_mock
    session.execute = AsyncMock(return_value=result_mock)

    repo = TaskRepository(session)
    campaigns = await repo.list_campaigns(limit=10)

    assert campaigns == [task1, task2]
    session.execute.assert_awaited_once()


# ID: d491539e-3e53-44c7-abdb-d91398076157
async def test_TaskRepository_list_children_for_campaigns():
    session = MagicMock()
    parent_ids = [uuid4(), uuid4()]

    expected_tasks = [MagicMock(), MagicMock()]
    scalars_result = MagicMock()
    scalars_result.all.return_value = expected_tasks
    execute_result = MagicMock()
    execute_result.scalars.return_value = scalars_result
    session.execute = AsyncMock(return_value=execute_result)

    repo = TaskRepository(session)

    result = await repo.list_children_for_campaigns(parent_ids)

    assert result == expected_tasks
    session.execute.assert_awaited_once()
