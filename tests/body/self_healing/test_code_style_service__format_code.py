"""Tests for code_style_service.format_code's Ruff invocation shape.

Ruff is launched directly, never through Poetry: a governed external target
need not have a pyproject.toml of its own (ADR-159 Notes). Only ``ruff format``
runs: ``ruff check --fix`` changes more than the layout.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from body.self_healing.code_style_service import format_code
from shared.utils.subprocess_utils import SubprocessCommandError, SubprocessResult


@pytest.mark.parametrize(
    ("write", "args"),
    [(True, ["format", "pkg/mod.py"]), (False, ["format", "--check", "pkg/mod.py"])],
)
def test_runs_only_ruff_format(write: bool, args: list[str]) -> None:
    with patch(
        "body.self_healing.code_style_service.run_direct_command",
        return_value=SubprocessResult(stdout="", stderr="", returncode=0),
    ) as mock_run:
        format_code(path="pkg/mod.py", write=write, cwd="/tmp/sandbox")

    mock_run.assert_called_once()
    assert mock_run.call_args.args[1:] == ("ruff", args)
    assert mock_run.call_args.kwargs["cwd"] == "/tmp/sandbox"
    assert mock_run.call_args.kwargs["allowed_returncodes"] == (0, 1)


def test_missing_ruff_fails_closed() -> None:
    """No installed Ruff -- fails before any phase's subprocess spawns."""
    with patch("shared.utils.subprocess_utils.shutil.which", return_value=None):
        with pytest.raises(SubprocessCommandError, match="ruff executable not found"):
            format_code(path="pkg/mod.py", write=True, cwd="/tmp/sandbox")


def test_genuine_tool_error_fails_closed() -> None:
    """A real Ruff exit >= 2 (genuine tool error, not a findings exit) raises."""
    completed = SimpleNamespace(returncode=2, stdout="", stderr="ruff: fatal error")
    with (
        patch(
            "shared.utils.subprocess_utils.shutil.which", return_value="/usr/bin/ruff"
        ),
        patch("shared.utils.subprocess_utils.subprocess.run", return_value=completed),
    ):
        with pytest.raises(SubprocessCommandError) as excinfo:
            format_code(path="pkg/mod.py", write=True, cwd="/tmp/sandbox")
    assert excinfo.value.exit_code == 2
