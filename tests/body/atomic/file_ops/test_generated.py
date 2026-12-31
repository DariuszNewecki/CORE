from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.file_ops import action_create_file
from shared.governance_token import authorize_execution


# ID: b7349351-5088-40de-9a85-8ce5b03b28d5
async def test_action_create_file():
    ctx = MagicMock()
    expected = MagicMock()

    with patch(
        "body.atomic.file_ops._validate_and_write",
        new=AsyncMock(return_value=expected),
    ) as mock_validate:
        # Normal case: write=True forwards all args to _validate_and_write
        with authorize_execution("file.create"):
            result = await action_create_file(
                "src/demo.py", "print('hi')", ctx, write=True, extra="x"
            )
        assert result is expected
        mock_validate.assert_awaited_once_with(
            "file.create", "src/demo.py", "print('hi')", ctx, True
        )

        # Default write=False
        mock_validate.reset_mock()
        with authorize_execution("file.create"):
            result = await action_create_file("src/demo.py", "print('hi')", ctx)
        assert result is expected
        mock_validate.assert_awaited_once_with(
            "file.create", "src/demo.py", "print('hi')", ctx, False
        )

    # Failure case: error from _validate_and_write propagates
    boom = ValueError("invalid syntax")
    with patch(
        "body.atomic.file_ops._validate_and_write",
        new=AsyncMock(side_effect=boom),
    ):
        with authorize_execution("file.create"):
            try:
                await action_create_file("src/bad.py", "!!!", ctx)
                raised = False
            except ValueError as exc:
                raised = exc is boom
        assert raised is True
