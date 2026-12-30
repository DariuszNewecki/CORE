from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.fix.ids import action_fix_ids
from shared.action_types import ActionResult


# ID: 3eac04f7-c79f-4ca9-9c47-2ab03de96a48
def test_action_fix_ids():
    ctx = MagicMock(name="CoreContext")

    expected = ActionResult(
        action_id="fix.ids",
        ok=True,
        data={"fixed": 3},
    )

    # The wrapper installed by @atomic_action enforces authorization via
    # verify_authorization (from shared.governance_token). Bypass it so the
    # action body can be exercised directly in the test.
    with patch(
        "shared.atomic_action.verify_authorization",
        MagicMock(return_value=None),
    ):
        mock_internal = AsyncMock(return_value=expected)

        with patch(
            "body.self_healing.id_tagging_service.fix_ids_internal",
            mock_internal,
        ):
            # Normal case: default write=False forwards context and write flag.
            result = asyncio.run(action_fix_ids(ctx))
            assert result is expected
            mock_internal.assert_awaited_once_with(ctx, write=False)

            # Explicit write=True is forwarded.
            mock_internal.reset_mock()
            result_write = asyncio.run(action_fix_ids(ctx, write=True))
            assert result_write is expected
            mock_internal.assert_awaited_once_with(ctx, write=True)

            # Failure case: an exception raised by the internal service propagates.
            mock_internal.reset_mock()
            mock_internal.side_effect = RuntimeError("boom")
            raised = False
            try:
                asyncio.run(action_fix_ids(ctx, write=True))
            except RuntimeError as exc:
                raised = True
                assert str(exc) == "boom"
            assert raised, (
                "action_fix_ids should propagate exceptions from fix_ids_internal"
            )
            mock_internal.assert_awaited_once_with(ctx, write=True)
