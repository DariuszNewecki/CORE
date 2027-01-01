from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from mind.logic.engines.workflow_gate.checks.ruff_format import RuffFormatCheck


# ID: 41f97b50-f8db-4818-8457-fbb60a998068
async def test_RuffFormatCheck_verify() -> None:
    # Build an instance without invoking a real constructor contract.
    check = RuffFormatCheck.__new__(RuffFormatCheck)
    check.check_type = "ruff_format"

    # Fake subprocess handle returned by asyncio.create_subprocess_exec.
    process = MagicMock()
    process.returncode = 0
    process.communicate = AsyncMock(return_value=(b"", b""))

    with patch(
        "mind.logic.engines.workflow_gate.checks.ruff_format.asyncio.create_subprocess_exec",
        new=AsyncMock(return_value=process),
    ) as mock_exec:
        violations = await RuffFormatCheck.verify(check, Path("src/foo.py"), {})

    assert violations == []

    # Verify ruff was invoked in format --check mode on the target file.
    called_args = mock_exec.await_args.args
    assert "ruff" in called_args
    assert "format" in called_args
    assert "--check" in called_args


# ID: c12be37f-4a4a-4b53-8af2-38f05593feee
def test_RuffFormatCheck():
    check = RuffFormatCheck()

    mock_process = MagicMock()
    mock_process.returncode = 0
    mock_process.communicate = AsyncMock(return_value=(b"", b""))

    mock_create = AsyncMock(return_value=mock_process)

    with patch(
        "mind.logic.engines.workflow_gate.checks.ruff_format.asyncio.create_subprocess_exec",
        mock_create,
    ):
        result = asyncio.run(check.verify(None, {}))

    assert result == []


# ID: 5d0c7a4e-3f1b-4b2a-9c6d-8e7f1a2b3c4d
def test_verify_reports_concise_unformatted_paths() -> None:
    """
    verify() reports one path per concise "unformatted" line and ignores summaries.

    When ruff exits with 1 and emits concise-format lines plus a summary line,
    the returned violations must contain exactly the affected file paths.
    """
    check = RuffFormatCheck()

    output = (
        "src/a.py:1:3: unformatted: File would be reformatted\n"
        "src/b.py:4:1: unformatted: File would be reformatted\n"
        "2 files would be reformatted, 5 files already formatted\n"
    )

    mock_process = MagicMock()
    mock_process.returncode = 1
    mock_process.communicate = AsyncMock(return_value=(output.encode(), b""))

    mock_create = AsyncMock(return_value=mock_process)

    with patch(
        "mind.logic.engines.workflow_gate.checks.ruff_format.asyncio.create_subprocess_exec",
        mock_create,
    ):
        result = asyncio.run(check.verify(None, {}))

    assert sorted(result) == ["src/a.py", "src/b.py"]
    assert len(result) == 2


# ID: 6e1d8b5f-4a2c-4c3b-8d7e-9f8a2b3c4d5e
def test_verify_respects_exclude_pattern_for_unformatted_paths() -> None:
    """
    verify() excludes paths matching exclude_pattern while still reporting others.

    With two unformatted files and an exclude_pattern matching only one of them,
    the excluded path is omitted and the other remains in the violations.
    """
    check = RuffFormatCheck()

    output = (
        "scripts/ignored.py:1:3: unformatted: File would be reformatted\n"
        "src/kept.py:4:1: unformatted: File would be reformatted\n"
        "2 files would be reformatted, 5 files already formatted\n"
    )

    mock_process = MagicMock()
    mock_process.returncode = 1
    mock_process.communicate = AsyncMock(return_value=(output.encode(), b""))

    mock_create = AsyncMock(return_value=mock_process)

    with patch(
        "mind.logic.engines.workflow_gate.checks.ruff_format.asyncio.create_subprocess_exec",
        mock_create,
    ):
        result = asyncio.run(check.verify(None, {"exclude_pattern": r"^scripts/"}))

    assert result == ["src/kept.py"]
