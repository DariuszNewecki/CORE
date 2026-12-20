from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from shared.workers.registry_sql import release_claims_held_by


# ID: 93f00065-b83c-415e-bf8d-6aed718213f1
async def test_release_claims_held_by():
    worker_uuid = uuid.uuid4()

    mock_result = MagicMock()
    mock_result.rowcount = 3

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    mock_begin_cm = MagicMock()
    mock_begin_cm.__aenter__ = AsyncMock(return_value=None)
    mock_begin_cm.__aexit__ = AsyncMock(return_value=None)
    mock_session.begin = MagicMock(return_value=mock_begin_cm)

    mock_session_cm = MagicMock()
    mock_session_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_cm.__aexit__ = AsyncMock(return_value=None)

    with patch("shared.workers.registry_sql.get_session", return_value=mock_session_cm):
        released = await release_claims_held_by(worker_uuid)

    assert released == 3
    mock_session.execute.assert_awaited_once()
    _, params = (
        mock_session.execute.call_args.args[0],
        mock_session.execute.call_args.args[1],
    )
    assert params == {"worker_uuid": worker_uuid}


import pytest

from shared.workers.registry_sql import touch_registry_heartbeat


@pytest.mark.asyncio
# ID: 139e5736-26a3-4e9e-a91c-febf6e87ab6a
async def test_touch_registry_heartbeat():
    worker_uuid = uuid.uuid4()

    mock_session = MagicMock()
    mock_session.execute = AsyncMock()
    mock_session.begin = MagicMock()
    mock_session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    mock_session.begin.return_value.__aexit__ = AsyncMock(return_value=False)

    mock_get_session = MagicMock()
    mock_get_session.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_get_session.return_value.__aexit__ = AsyncMock(return_value=False)

    with patch("shared.workers.registry_sql.get_session", mock_get_session):
        await touch_registry_heartbeat(worker_uuid)

    mock_session.execute.assert_awaited_once()
    args, _kwargs = mock_session.execute.call_args
    assert args[1] == {"worker_uuid": worker_uuid}


import asyncio


# ID: fd00a07c-aad3-4ebe-aa64-e67122ad7a44
def test_upsert_worker_registration():
    from shared.workers.registry_sql import upsert_worker_registration

    mock_session = MagicMock()
    mock_session.begin = MagicMock()
    mock_session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    mock_session.begin.return_value.__aexit__ = AsyncMock(return_value=None)
    mock_session.execute = AsyncMock()

    mock_session_ctx = MagicMock()
    mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_ctx.__aexit__ = AsyncMock(return_value=None)

    worker_uuid = uuid.uuid4()

    with patch(
        "shared.workers.registry_sql.get_session",
        return_value=mock_session_ctx,
    ):
        asyncio.run(
            upsert_worker_registration(
                worker_uuid=worker_uuid,
                worker_name="worker-1",
                worker_class="MyWorker",
                phase="running",
                declaration_name="my_declaration",
            )
        )

    mock_session.execute.assert_awaited_once()
    call_args = mock_session.execute.call_args
    params = call_args[0][1]
    assert params["worker_uuid"] == worker_uuid
    assert params["worker_name"] == "worker-1"
    assert params["worker_class"] == "MyWorker"
    assert params["phase"] == "running"
    assert params["declaration_name"] == "my_declaration"
    mock_session.begin.assert_called_once()
