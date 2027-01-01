from __future__ import annotations


# ID: 44d46df3-6ef8-4fdb-820f-910172af4dca
def test_action_sync_database():
    import asyncio
    from unittest.mock import AsyncMock, MagicMock, patch

    from body.atomic.sync_actions.sync_actions import action_sync_database
    from shared.action_types import ActionResult
    from shared.context import CoreContext
    from shared.governance_token import authorize_execution

    ctx = MagicMock(spec=CoreContext)

    # Case 1: write=False -> early return dry_run
    with authorize_execution("sync.db"):
        result = asyncio.run(action_sync_database(ctx, write=False))

    assert isinstance(result, ActionResult)
    assert result.action_id == "sync.db"
    assert result.ok is True
    assert result.data == {
        "symbols_synced": 0,
        "relationships_created": 0,
        "dry_run": True,
    }
    assert result.duration_sec >= 0

    # Case 2: write=True -> session + run_sync_with_db happy path
    session = MagicMock()
    begin_cm = MagicMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_cm)

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=session)
    session_cm.__aexit__ = AsyncMock(return_value=False)

    sync_result = MagicMock()
    sync_result.data = {
        "scanned": 12,
        "inserted": 4,
        "updated": 5,
        "deleted": 3,
    }

    with (
        patch(
            "body.atomic.sync_actions.sync_actions.get_session",
            MagicMock(return_value=session_cm),
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.run_sync_with_db",
            AsyncMock(return_value=sync_result),
        ) as mock_run_sync,
    ):
        with authorize_execution("sync.db"):
            result = asyncio.run(action_sync_database(ctx, write=True))

    mock_run_sync.assert_awaited_once_with(session)
    assert result.action_id == "sync.db"
    assert result.ok is True
    assert result.data == {
        "symbols_synced": 12,
        "inserted": 4,
        "updated": 5,
        "deleted": 3,
        "dry_run": False,
    }
    assert result.duration_sec >= 0

    # Case 3: write=True and run_sync_with_db raises -> error ActionResult
    boom = RuntimeError("db exploded")

    with (
        patch(
            "body.atomic.sync_actions.sync_actions.get_session",
            MagicMock(return_value=session_cm),
        ),
        patch(
            "body.atomic.sync_actions.sync_actions.run_sync_with_db",
            AsyncMock(side_effect=boom),
        ),
    ):
        with authorize_execution("sync.db"):
            result = asyncio.run(action_sync_database(ctx, write=True))

    assert result.action_id == "sync.db"
    assert result.ok is False
    assert result.data == {"error": "db exploded"}
    assert result.duration_sec >= 0
