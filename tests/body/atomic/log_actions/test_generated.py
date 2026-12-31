from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.log_actions import action_maintain_log_partitions
from shared.context import CoreContext
from shared.governance_token import authorize_execution


# ID: f962e2b3-68e8-4aa2-ac9b-ad42173d2cc8
def test_action_maintain_log_partitions():
    core_context = MagicMock(spec=CoreContext)

    # --- Path 1: dry-run (write=False) returns planned partitions, no DB touched ---
    with authorize_execution("log.maintain_partitions"):
        result = asyncio.run(
            action_maintain_log_partitions(core_context, write=False, advance_months=2)
        )

    assert result.action_id == "log.maintain_partitions"
    assert result.ok is True
    assert result.data["dry_run"] is True
    assert result.data["advance_months"] == 2
    assert len(result.data["planned"]) == 2
    assert all(p.startswith("core.llm_exchange_log_") for p in result.data["planned"])
    assert isinstance(result.duration_sec, float)

    # --- Path 2: write=True, partitions already exist -> skipped, ok True ---
    existing_result = MagicMock()
    existing_result.first.return_value = (1,)

    session_exists = AsyncMock()
    session_exists.execute = AsyncMock(return_value=existing_result)
    session_exists.commit = AsyncMock()

    class _SessionCtxExists:
        async def __aenter__(self):
            return session_exists

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxExists()):
        with authorize_execution("log.maintain_partitions"):
            result_skip = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_skip.action_id == "log.maintain_partitions"
    assert result_skip.ok is True
    assert result_skip.data["dry_run"] is False
    assert len(result_skip.data["skipped"]) == 1
    assert result_skip.data["created"] == []
    assert result_skip.data["errors"] == []
    session_exists.commit.assert_not_awaited()

    # --- Path 3: write=True, partition missing -> created, ok True ---
    missing_result = MagicMock()
    missing_result.first.return_value = None

    session_create = AsyncMock()
    session_create.execute = AsyncMock(return_value=missing_result)
    session_create.commit = AsyncMock()

    class _SessionCtxCreate:
        async def __aenter__(self):
            return session_create

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxCreate()):
        with authorize_execution("log.maintain_partitions"):
            result_create = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_create.ok is True
    assert len(result_create.data["created"]) == 1
    assert result_create.data["skipped"] == []
    assert result_create.data["errors"] == []
    session_create.commit.assert_awaited_once()

    # --- Path 4: write=True, DB error -> errors recorded, ok False ---
    session_err = AsyncMock()
    session_err.execute = AsyncMock(side_effect=RuntimeError("db down"))
    session_err.commit = AsyncMock()

    class _SessionCtxErr:
        async def __aenter__(self):
            return session_err

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxErr()):
        with authorize_execution("log.maintain_partitions"):
            result_err = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_err.ok is False
    assert result_err.data["created"] == []
    assert result_err.data["skipped"] == []
    assert len(result_err.data["errors"]) == 1
    assert "db down" in result_err.data["errors"][0]
