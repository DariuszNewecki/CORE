"""mypy runs against the audited project's environment, not PATH's.

Repro (review 2026-12-13): a venv with ``pip install core-runtime`` and a
system mypy on PATH. That mypy looked for third-party packages in its own
site-packages, every ``import typer`` read ``import-not-found``, and the
audit said FAIL with 342 BLOCK findings marked proven. The gate now passes
``--python-executable`` (the project's interpreter), and a declared
dependency that is still missing makes the gate NOT EVALUATED, never a
proven violation.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from mind.logic.engines.workflow_gate.base_check import StructuredViolation
from mind.logic.engines.workflow_gate.checks.import_resolution import (
    ImportResolutionCheck,
)
from mind.logic.engines.workflow_gate.checks.quality import QualityGateCheck
from mind.logic.engines.workflow_gate.mypy_env import (
    environment_gaps,
    mypy_args,
    project_python,
)


_PYPROJECT = """
[project]
name = "demo"
dependencies = ["typer>=0.9", "python-dotenv"]

[tool.poetry.group.dev.dependencies]
types-PyYAML = "^6.0"
"""

_MISSING_TYPER = (
    "src/cli/main.py:3: error: Cannot find implementation or library stub for "
    'module named "typer"  [import-not-found]\n'
)
_MISSING_YAML_STUBS = (
    'src/cfg.py:1: error: Library stubs not installed for "yaml"  [import-untyped]\n'
)
_STALE_FIRST_PARTY = (
    "src/old.py:2: error: Cannot find implementation or library stub for "
    'module named "features.legacy"  [import-not-found]\n'
)
_TYPE_ERROR = "src/a.py:10: error: Item None has no attribute x  [union-attr]\n"


def _project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(_PYPROJECT)
    (tmp_path / "src").mkdir()
    return tmp_path


def _resolver(root: Path) -> MagicMock:
    pr = MagicMock()
    pr.repo_root = root
    return pr


def _proc(returncode: int, stdout: str) -> AsyncMock:
    return AsyncMock(
        return_value=SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")
    )


def test_mypy_args_uses_project_venv(tmp_path: Path) -> None:
    py = tmp_path / ".venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("")
    assert mypy_args(["mypy", "src/"], tmp_path) == [
        "mypy",
        "--python-executable",
        str(py),
        "src/",
    ]


def test_mypy_args_falls_back_to_running_interpreter(tmp_path: Path) -> None:
    assert project_python(tmp_path) == sys.executable
    assert mypy_args(["mypy", "--python-executable=/x", "src/"], tmp_path) == [
        "mypy",
        "--python-executable=/x",
        "src/",
    ]


def test_environment_gaps_lists_only_declared_dependencies(tmp_path: Path) -> None:
    root = _project(tmp_path)
    output = _MISSING_TYPER + _MISSING_YAML_STUBS + _STALE_FIRST_PARTY
    assert environment_gaps(output, root) == ["typer", "yaml"]


def test_mypy_gate_missing_dependency_is_not_evaluated(tmp_path: Path) -> None:
    """The repro: before the fix this returned one BLOCK per file."""
    root = _project(tmp_path)
    check = QualityGateCheck(_resolver(root), "mypy_check", ["mypy", "src/"])
    run = _proc(1, _MISSING_TYPER * 3 + _TYPE_ERROR)
    with patch(
        "mind.logic.engines.workflow_gate.checks.quality.run_command_async", run
    ):
        result = asyncio.run(check.verify(None, {}))

    assert len(result) == 1
    v = result[0]
    assert isinstance(v, StructuredViolation)
    assert v.context["finding_type"] == "ENFORCEMENT_UNAVAILABLE"
    assert v.context["reason"] == "environment_incomplete"
    assert v.context["missing_modules"] == ["typer"]
    cmd = run.call_args.args[0]
    assert cmd[:2] == ["mypy", "--python-executable"]


def test_mypy_gate_fatal_exit_is_not_evaluated(tmp_path: Path) -> None:
    root = _project(tmp_path)
    check = QualityGateCheck(_resolver(root), "mypy_check", ["mypy", "src/"])
    with patch(
        "mind.logic.engines.workflow_gate.checks.quality.run_command_async",
        _proc(2, "error: Error importing plugin 'pydantic.mypy'"),
    ):
        result = asyncio.run(check.verify(None, {}))
    assert [v.context["reason"] for v in result] == ["tool_error"]


def test_mypy_gate_still_reports_real_errors(tmp_path: Path) -> None:
    root = _project(tmp_path)
    check = QualityGateCheck(_resolver(root), "mypy_check", ["mypy", "src/"])
    with patch(
        "mind.logic.engines.workflow_gate.checks.quality.run_command_async",
        _proc(1, _TYPE_ERROR + _STALE_FIRST_PARTY),
    ):
        result = asyncio.run(check.verify(None, {}))
    assert sorted(v.file_path for v in result) == ["src/a.py", "src/old.py"]
    assert all("finding_type" not in v.context for v in result)


def test_import_resolution_missing_dependency_is_not_evaluated(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    check = ImportResolutionCheck(root)
    params = {"tools": [{"tool": "mypy", "args": [], "filter": "import-not-found"}]}
    with patch(
        "mind.logic.engines.workflow_gate.checks.import_resolution.run_command_async",
        _proc(1, _MISSING_TYPER),
    ):
        result = asyncio.run(check.verify(None, params))
    assert len(result) == 1
    assert isinstance(result[0], StructuredViolation)
    assert result[0].context["reason"] == "environment_incomplete"


def test_import_resolution_stale_namespace_still_fires(tmp_path: Path) -> None:
    root = _project(tmp_path)
    check = ImportResolutionCheck(root)
    params = {
        "tools": [
            {
                "tool": "mypy",
                "args": [],
                "filter_all": ["import-not-found", "features."],
            }
        ]
    }
    with patch(
        "mind.logic.engines.workflow_gate.checks.import_resolution.run_command_async",
        _proc(1, _STALE_FIRST_PARTY),
    ):
        result = asyncio.run(check.verify(None, params))
    assert len(result) == 1
    assert isinstance(result[0], str)
    assert "features.legacy" in result[0]
