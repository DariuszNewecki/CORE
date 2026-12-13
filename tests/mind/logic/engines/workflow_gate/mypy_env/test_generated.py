from __future__ import annotations

from unittest.mock import patch

from mind.logic.engines.workflow_gate.mypy_env import environment_gaps


# ID: 1e6a915f-10a8-4211-9a2e-2943d2524d57
def test_environment_gaps():
    output = (
        'foo.py:1: error: Cannot find implementation or library stub for module named "requests"  [import]\n'
        'bar.py:2: error: Cannot find implementation or library stub for module named "unknown_mod"  [import]\n'
        'baz.py:3: error: Library stubs not installed for "yaml"  [import]\n'
        'qux.py:4: error: Cannot find implementation or library stub for module named "requests"  [import]\n'
    )

    with (
        patch(
            "mind.logic.engines.workflow_gate.mypy_env._declared_distributions",
            return_value={"requests", "pyyaml", "yaml"},
        ),
        patch(
            "mind.logic.engines.workflow_gate.mypy_env._is_declared",
            side_effect=lambda mod, declared: mod in declared,
        ),
    ):
        result = environment_gaps(output, "/repo")

    assert result == ["requests", "yaml"]


from mind.logic.engines.workflow_gate.mypy_env import mypy_args


# ID: 1048f70a-b4e3-4638-acdd-e7f4b00ea58e
def test_mypy_args():
    with patch(
        "mind.logic.engines.workflow_gate.mypy_env.project_python",
        return_value="/usr/bin/python3",
    ) as mock_project_python:
        result = mypy_args(["mypy", "src/foo.py"], "/repo")

    assert result == ["mypy", "--python-executable", "/usr/bin/python3", "src/foo.py"]
    mock_project_python.assert_called_once_with("/repo")


from pathlib import Path

from mind.logic.engines.workflow_gate.mypy_env import project_python


# ID: 5f9bf5a3-858a-43f9-a107-c5640c159706
def test_project_python(tmp_path: Path) -> None:
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    python_exe = venv_bin / "python"
    python_exe.write_text("")

    with patch(
        "mind.logic.engines.workflow_gate.mypy_env._root",
        return_value=tmp_path,
    ):
        result = project_python(tmp_path)

    assert result == str(python_exe)
