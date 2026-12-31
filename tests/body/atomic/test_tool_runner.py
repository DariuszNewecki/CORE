# tests/body/atomic/test_tool_runner.py

"""Unit tests for ToolRunner — the validated-diff subprocess sanctuary (#719)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from body.atomic.tool_runner import ToolRunner


# ID: d1e2f3a4-5b6c-4d7e-8f9a-0b1c2d3e4f5a
def test_run_git_builds_correct_argv(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        ToolRunner.run_git(tmp_path, "apply", "--whitespace=nowarn")
        args = mock_run.call_args[0][0]
    assert args == [
        "git",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "core.fsmonitor=false",
        "-C",
        str(tmp_path),
        "apply",
        "--whitespace=nowarn",
    ]


# ID: e2f3a4b5-6c7d-4e8f-9a0b-1c2d3e4f5a6b
def test_run_git_passes_stdin(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        ToolRunner.run_git(tmp_path, "apply", stdin="--- a/f\n+++ b/f\n")
        _, kwargs = mock_run.call_args
    assert kwargs["input"] == "--- a/f\n+++ b/f\n"


# ID: f3a4b5c6-7d8e-4f9a-0b1c-2d3e4f5a6b7c
def test_run_ruff_returns_true_on_zero_exit(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        assert ToolRunner.run_ruff(tmp_path, ["src/foo.py"]) is True


# ID: a4b5c6d7-8e9f-4a0b-1c2d-3e4f5a6b7c8d
def test_run_ruff_returns_false_on_nonzero_exit(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1)
        assert ToolRunner.run_ruff(tmp_path, ["src/bad.py"]) is False


# ID: b5c6d7e8-9f0a-4b1c-2d3e-4f5a6b7c8d9e
def test_run_ruff_uses_worktree_as_cwd(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        ToolRunner.run_ruff(tmp_path, ["src/foo.py"])
        _, kwargs = mock_run.call_args
    assert kwargs["cwd"] == str(tmp_path)


# --- general validation (ADR-168 Amendment 2026-10-10 A3) ---


# ID: 91fd10d4-9ecb-4c6c-bbbc-0479fb5f9362
def test_run_ruff_paths_skips_files_the_patch_deleted(tmp_path: Path) -> None:
    (tmp_path / "kept.py").write_text("x = 1\n")
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        assert ToolRunner.run_ruff_paths(tmp_path, ["kept.py", "deleted.py"]) is True
        args = mock_run.call_args[0][0]
    assert args == [sys.executable, "-P", "-m", "ruff", "check", "kept.py"]


# ID: 3cbba9e9-bbba-4e1b-a3b8-08128faef7fe
def test_run_ruff_paths_with_only_deleted_files_runs_nothing(tmp_path: Path) -> None:
    with patch("body.atomic.tool_runner.subprocess.run") as mock_run:
        assert ToolRunner.run_ruff_paths(tmp_path, ["deleted.py"]) is True
    mock_run.assert_not_called()


# ID: 3a5779d7-dd2c-4f15-b400-c0851e57e0dd
def test_tool_runner_runs_no_candidate_code() -> None:
    """F1: the audit that imports a candidate's engine is a sandbox job; the
    plain-subprocess runners and their bootstraps are gone."""
    import body.atomic.tool_runner as tool_runner

    for gone in (
        "run_full_audit_subprocess",
        "run_audit_rule_subprocess",
    ):
        assert not hasattr(ToolRunner, gone)
    for gone in ("FULL_AUDIT_SUBPROCESS_BOOTSTRAP", "AUDIT_SUBPROCESS_BOOTSTRAP"):
        assert not hasattr(tool_runner, gone)


# ID: 9c3e7a1f-2b4d-4e6a-8f0c-5d7b9e1a3c62
def test_ruff_unfixable_errors_ignores_fixable_reports_the_rest(
    tmp_path: Path,
) -> None:
    """Real ruff: an unused import (auto-fixable) passes; an error no fix can
    repair (F821 here, E721 in #1365) is reported."""
    fixable = "import os\n\n\ndef test_x() -> None:\n    assert True\n"
    assert ToolRunner.ruff_unfixable_errors(tmp_path, "tests/test_g.py", fixable) == ""

    unfixable = "def test_x() -> None:\n    assert undefined_name\n"
    report = ToolRunner.ruff_unfixable_errors(tmp_path, "tests/test_g.py", unfixable)
    assert "F821" in report
    assert not (tmp_path / "tests").exists()  # stdin only, nothing written


def test_ruff_fixed_repairs_a_generated_test_and_survives_a_ruff_error(
    tmp_path: Path,
) -> None:
    clean = "def test_x() -> None:\n    assert True\n"
    fixed = ToolRunner.ruff_fixed(tmp_path, "tests/test_g.py", "import os\n" + clean)
    assert fixed == clean
    (tmp_path / "ruff.toml").write_text("not valid")
    assert ToolRunner.ruff_fixed(tmp_path, "tests/test_g.py", clean) == clean


_BAD = "import os\n\n\ndef test_x() -> None:\n    assert undefined_name\n"


def _every_ruff_run(root: Path) -> None:
    (root / "good.py").write_text("x = 1\n")
    (root / "bad.py").write_text(_BAD)
    assert ToolRunner.run_ruff_paths(root, ["good.py"]) is True
    assert ToolRunner.run_ruff_paths(root, ["bad.py"]) is False
    assert "F821" in ToolRunner.ruff_report(root, ["bad.py"])
    assert "F821" in ToolRunner.ruff_unfixable_errors(root, "bad.py", _BAD)
    assert "import os" not in ToolRunner.ruff_fixed(root, "bad.py", _BAD)


def test_ruff_is_found_when_path_does_not_name_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A normal terminal does not have the release's own programs on PATH."""
    monkeypatch.setenv("PATH", "/nowhere")
    _every_ruff_run(tmp_path)


def test_a_ruff_module_in_the_patched_tree_is_not_run(tmp_path: Path) -> None:
    (tmp_path / "ruff.py").write_text("open('it_ran', 'w').close()\n")
    _every_ruff_run(tmp_path)
    assert not (tmp_path / "it_ran").exists()
