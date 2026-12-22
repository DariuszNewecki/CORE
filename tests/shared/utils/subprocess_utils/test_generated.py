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


from pathlib import Path
from unittest.mock import MagicMock

import pytest

from shared.utils.subprocess_utils import run_compose_command


@pytest.mark.asyncio
# ID: cde282eb-7d82-4d76-a7e6-ab7d8b75fa17
async def test_run_compose_command():
    mock_process = MagicMock()
    mock_process.communicate = AsyncMock(return_value=(b"  hello \n", b" warn \n"))
    mock_process.returncode = 0

    mock_create = AsyncMock(return_value=mock_process)

    with patch(
        "shared.utils.subprocess_utils.asyncio.create_subprocess_exec",
        mock_create,
    ):
        result = await run_compose_command(
            ["docker", "compose", "ps"], cwd=Path("/tmp"), env={"A": "1"}
        )

    mock_create.assert_awaited_once()
    mock_process.communicate.assert_awaited_once()

    assert result.stdout == "hello"
    assert result.stderr == "warn"
    assert result.returncode == 0
