from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from body.atomic.fix.capability_tagging import action_fix_capability_tagging
from shared.governance_token import authorize_execution


# ID: 95d7c4f9-acf0-4f6c-8bc6-725cb4f91471
def test_action_fix_capability_tagging():
    # --- Early return: cognitive_service is None ---
    ctx = MagicMock()
    ctx.cognitive_service = None
    ctx.capability_tagging_service = MagicMock()
    ctx.knowledge_service = MagicMock()

    with authorize_execution("fix.capability_tagging"):
        result = asyncio.run(action_fix_capability_tagging(ctx, write=False, limit=5))

    assert result.action_id == "fix.capability_tagging"
    assert result.ok is False
    assert result.data["error"] == "cognitive_service not available"
    assert result.data["write"] is False
    assert result.data["limit"] == 5
    assert result.duration_sec == 0.0

    # --- Early return: capability_tagging_service is None ---
    ctx2 = MagicMock()
    ctx2.cognitive_service = MagicMock()
    ctx2.capability_tagging_service = None
    ctx2.knowledge_service = MagicMock()

    with authorize_execution("fix.capability_tagging"):
        result = asyncio.run(action_fix_capability_tagging(ctx2, write=True, limit=10))

    assert result.action_id == "fix.capability_tagging"
    assert result.ok is False
    assert (
        result.data["error"]
        == "capability_tagging_service not initialized — composition root must wire it"
    )
    assert result.data["write"] is True
    assert result.data["limit"] == 10
    assert result.duration_sec == 0.0

    # --- Success path ---
    ctx3 = MagicMock()
    ctx3.cognitive_service = MagicMock()
    ctx3.knowledge_service = MagicMock()
    ctx3.capability_tagging_service = MagicMock()
    ctx3.capability_tagging_service.run = AsyncMock(return_value=None)

    with authorize_execution("fix.capability_tagging"):
        result = asyncio.run(action_fix_capability_tagging(ctx3, write=True, limit=3))

    assert result.action_id == "fix.capability_tagging"
    assert result.ok is True
    assert result.data == {"write": True, "limit": 3}
    assert result.duration_sec >= 0.0

    ctx3.capability_tagging_service.run.assert_awaited_once()
    call_kwargs = ctx3.capability_tagging_service.run.await_args.kwargs
    assert call_kwargs["cognitive_service"] is ctx3.cognitive_service
    assert call_kwargs["knowledge_service"] is ctx3.knowledge_service
    assert call_kwargs["write"] is True
    assert call_kwargs["dry_run"] is False
    assert call_kwargs["limit"] == 3
    assert "session_factory" in call_kwargs

    # --- dry_run should be inverse of write ---
    ctx3.capability_tagging_service.run.reset_mock()
    with authorize_execution("fix.capability_tagging"):
        result_dry = asyncio.run(
            action_fix_capability_tagging(ctx3, write=False, limit=0)
        )
    assert result_dry.ok is True
    call_kwargs = ctx3.capability_tagging_service.run.await_args.kwargs
    assert call_kwargs["write"] is False
    assert call_kwargs["dry_run"] is True
    assert call_kwargs["limit"] == 0

    # --- Exception path catches and returns ok=False ---
    ctx4 = MagicMock()
    ctx4.cognitive_service = MagicMock()
    ctx4.knowledge_service = MagicMock()
    ctx4.capability_tagging_service = MagicMock()
    ctx4.capability_tagging_service.run = AsyncMock(side_effect=RuntimeError("boom"))

    with authorize_execution("fix.capability_tagging"):
        result_err = asyncio.run(
            action_fix_capability_tagging(ctx4, write=True, limit=7)
        )

    assert result_err.action_id == "fix.capability_tagging"
    assert result_err.ok is False
    assert result_err.data["error"] == "boom"
    assert result_err.data["write"] is True
    assert result_err.data["limit"] == 7
    assert result_err.duration_sec >= 0.0
