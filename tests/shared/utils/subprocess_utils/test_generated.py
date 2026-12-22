from __future__ import annotations

from unittest.mock import AsyncMock, patch

from shared.utils.subprocess_utils import run_vulture


# ID: b6361940-71f0-4bb8-93e7-805ad7d695fc
async def test_run_vulture():
    mock_result = object()
    with patch(
        "shared.utils.subprocess_utils.run_command_async",
        new=AsyncMock(return_value=mock_result),
    ) as mock_run:
        import sys

        result = await run_vulture(
            target="src",
            repo_root="/tmp/repo",
            confidence=90,
            ignore_decorators=["app.route"],
            ignore_names=["main"],
        )

        expected_cmd = [
            sys.executable,
            "-m",
            "vulture",
            "src",
            "--min-confidence",
            "90",
            "--ignore-decorators",
            "app.route",
            "--ignore-names",
            "main",
        ]
        mock_run.assert_awaited_once_with(expected_cmd, cwd="/tmp/repo")
        assert result is mock_result
