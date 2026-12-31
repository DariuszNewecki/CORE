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


import pytest

from body.atomic.file_ops import action_edit_file
from shared.action_types import ActionResult


@pytest.mark.asyncio
# ID: 433074d5-2dcb-46c4-8b90-27f13ea82736
async def test_action_edit_file():
    from shared.governance_token import GovernanceBypassError

    # --- Governance gate: calling without authorization must be rejected ---
    with pytest.raises(GovernanceBypassError):
        await action_edit_file("a.py", "x = 1", MagicMock())

    # --- Normal case: delegates to _validate_and_write with action id "file.edit" ---
    expected = ActionResult(
        action_id="file.edit",
        ok=True,
        data={"file_path": "a.py"},
        duration_sec=0.01,
        impact=None,
        logs=[],
        warnings=[],
        suggestions=[],
    )
    fake_validate_and_write = AsyncMock(return_value=expected)
    ctx = MagicMock()

    with (
        patch("body.atomic.file_ops._validate_and_write", fake_validate_and_write),
        authorize_execution("file.edit"),
    ):
        result = await action_edit_file("a.py", "x = 1", ctx, write=True, extra=42)

    assert result is expected
    assert result.ok is True
    assert result.action_id == "file.edit"
    fake_validate_and_write.assert_awaited_once_with(
        "file.edit", "a.py", "x = 1", ctx, True
    )

    # --- write defaults to False ---
    fake_validate_and_write.reset_mock()
    fake_validate_and_write.return_value = expected
    with (
        patch("body.atomic.file_ops._validate_and_write", fake_validate_and_write),
        authorize_execution("file.edit"),
    ):
        await action_edit_file("b.py", "y = 2", ctx)

    fake_validate_and_write.assert_awaited_once_with(
        "file.edit", "b.py", "y = 2", ctx, False
    )

    # --- Failure propagation: error raised by _validate_and_write must surface ---
    failing = AsyncMock(side_effect=ValueError("path escapes workspace"))
    with (
        patch("body.atomic.file_ops._validate_and_write", failing),
        authorize_execution("file.edit"),
    ):
        with pytest.raises(ValueError, match="path escapes workspace"):
            await action_edit_file("/etc/passwd", "boom", ctx)

    failing.assert_awaited_once_with("file.edit", "/etc/passwd", "boom", ctx, False)


from body.atomic.file_ops import action_read_file
from shared.action_types import ActionImpact


# ID: 869da4a8-a194-45c7-9acd-3c0b7cac3cb0
def test_action_read_file(tmp_path):
    import asyncio

    # Prepare a real file in the repo path so the normal path exercises the
    # actual read logic without mocking filesystem I/O.
    (tmp_path / "hello.txt").write_text("hello world", encoding="utf-8")

    core_context = MagicMock()
    core_context.git_service.repo_path = tmp_path

    # Normal case: existing file is read successfully.
    with authorize_execution("file.read"):
        result = asyncio.run(action_read_file("hello.txt", core_context))

    assert isinstance(result, ActionResult)
    assert result.action_id == "file.read"
    assert result.ok is True
    assert result.data == {"content": "hello world", "path": "hello.txt"}
    assert result.impact == ActionImpact.READ_ONLY
    assert result.duration_sec >= 0.0

    # Failure case: missing file triggers FileNotFoundError which is caught.
    with authorize_execution("file.read"):
        result_missing = asyncio.run(
            action_read_file("does_not_exist.txt", core_context)
        )

    assert isinstance(result_missing, ActionResult)
    assert result_missing.action_id == "file.read"
    assert result_missing.ok is False
    assert "error" in result_missing.data
    assert "File not found: does_not_exist.txt" in result_missing.data["error"]
    assert result_missing.impact is None
    assert result_missing.duration_sec >= 0.0

    # Failure case: unreadable content (e.g. invalid UTF-8) is caught too.
    (tmp_path / "binary.bin").write_bytes(b"\xff\xfe\x00\x01")

    with authorize_execution("file.read"):
        result_decode = asyncio.run(action_read_file("binary.bin", core_context))

    assert result_decode.ok is False
    assert "error" in result_decode.data
    assert result_decode.impact is None
