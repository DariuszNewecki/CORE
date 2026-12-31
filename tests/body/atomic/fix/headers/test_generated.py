from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.fix.headers import action_fix_headers
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


@pytest.mark.asyncio
# ID: 42c7953c-8b0b-491f-ab58-51267810b6b2
async def test_action_fix_headers():
    ctx = MagicMock()

    # --- normal case: write=True forwarded to fix_headers_internal ---
    expected = ActionResult(
        action_id="fix.headers",
        ok=True,
        data={"fixed": 3},
        duration_sec=0.1,
        impact=None,
        logs=["done"],
        warnings=[],
        suggestions=[],
    )
    with patch(
        "body.self_healing.header_service.fix_headers_internal",
        new=AsyncMock(return_value=expected),
    ) as mock_internal:
        with authorize_execution("fix.headers"):
            result = await action_fix_headers(ctx, write=True)

        assert result is expected
        assert result.ok is True
        assert result.data == {"fixed": 3}
        assert result.action_id == "fix.headers"
        mock_internal.assert_awaited_once_with(ctx, write=True)

    # --- default write=False case ---
    dry_expected = ActionResult(
        action_id="fix.headers",
        ok=True,
        data={"would_fix": 3},
        duration_sec=0.05,
        impact=None,
        logs=[],
        warnings=[],
        suggestions=[],
    )
    with patch(
        "body.self_healing.header_service.fix_headers_internal",
        new=AsyncMock(return_value=dry_expected),
    ) as mock_internal:
        with authorize_execution("fix.headers"):
            result = await action_fix_headers(ctx)

        assert result is dry_expected
        assert result.action_id == "fix.headers"
        mock_internal.assert_awaited_once_with(ctx, write=False)

    # --- failure case: exception from fix_headers_internal propagates unchanged ---
    with patch(
        "body.self_healing.header_service.fix_headers_internal",
        new=AsyncMock(side_effect=RuntimeError("header boom")),
    ) as mock_internal:
        with authorize_execution("fix.headers"):
            with pytest.raises(RuntimeError, match="header boom"):
                await action_fix_headers(ctx, write=True)

        mock_internal.assert_awaited_once_with(ctx, write=True)

    # --- failure result (ok=False) returned by internal is propagated as-is ---
    failure_result = ActionResult(
        action_id="fix.headers",
        ok=False,
        data={},
        duration_sec=0.2,
        impact=None,
        logs=[],
        warnings=["failed"],
        suggestions=[],
    )
    with patch(
        "body.self_healing.header_service.fix_headers_internal",
        new=AsyncMock(return_value=failure_result),
    ) as mock_internal:
        with authorize_execution("fix.headers"):
            result = await action_fix_headers(ctx, write=False)

        assert result is failure_result
        assert result.ok is False
        assert result.warnings == ["failed"]
        mock_internal.assert_awaited_once_with(ctx, write=False)
