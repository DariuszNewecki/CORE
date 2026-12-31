from __future__ import annotations


# ID: e28c9bfa-a94c-4794-a53a-2ad403f4131e
async def test_action_fix_duplicate_ids() -> None:
    from unittest.mock import AsyncMock, MagicMock, patch

    from body.atomic.fix.duplicate_ids import action_fix_duplicate_ids
    from shared.action_types import ActionResult
    from shared.governance_token import authorize_execution

    expected = ActionResult(
        action_id="fix.duplicate_ids",
        ok=True,
        data={"fixed": 3},
        duration_sec=0.1,
    )
    failing = ActionResult(
        action_id="fix.duplicate_ids",
        ok=False,
        data={"error": "db down"},
        duration_sec=0.2,
    )

    ctx = MagicMock(name="core_context")

    # Normal case: delegates to fix_duplicate_ids_internal with write flag and kwargs.
    internal = AsyncMock(return_value=expected)
    with patch(
        "body.self_healing.duplicate_id_service.fix_duplicate_ids_internal",
        internal,
    ):
        with authorize_execution("fix.duplicate_ids"):
            result = await action_fix_duplicate_ids(ctx, write=True)

    assert result is expected
    internal.assert_awaited_once()
    call_args, call_kwargs = internal.await_args
    assert call_args[0] is ctx
    assert call_kwargs["write"] is True

    # Default write=False is passed through.
    internal_default = AsyncMock(return_value=expected)
    with patch(
        "body.self_healing.duplicate_id_service.fix_duplicate_ids_internal",
        internal_default,
    ):
        with authorize_execution("fix.duplicate_ids"):
            result_default = await action_fix_duplicate_ids(ctx)

    assert result_default is expected
    assert internal_default.await_args.kwargs["write"] is False

    # Failure result is propagated unchanged.
    internal_fail = AsyncMock(return_value=failing)
    with patch(
        "body.self_healing.duplicate_id_service.fix_duplicate_ids_internal",
        internal_fail,
    ):
        with authorize_execution("fix.duplicate_ids"):
            result_fail = await action_fix_duplicate_ids(ctx, write=False)

    assert result_fail is failing
    assert result_fail.ok is False

    # Exceptions from the internal orchestrator propagate.
    internal_exc = AsyncMock(side_effect=RuntimeError("boom"))
    with patch(
        "body.self_healing.duplicate_id_service.fix_duplicate_ids_internal",
        internal_exc,
    ):
        with authorize_execution("fix.duplicate_ids"):
            raised = False
            try:
                await action_fix_duplicate_ids(ctx, write=True)
            except RuntimeError as exc:
                raised = True
                assert str(exc) == "boom"
    assert raised
