# tests/will/autonomy/test_plan_to_proposal.py
"""Which orders and plans can become a proposal (#1728).

Fail-closed: whatever cannot be one patch of files CORE writes is refused
with its reason, before the code is paid for.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from shared.models.execution_models import ExecutionTask, TaskParams
from will.autonomy.plan_to_proposal import (
    PlanConversionRefused,
    changed_sources,
    check_order_plan,
    order_planning_note,
    order_target_files,
    refuse_workflow,
)
from will.autonomy.proposal import _SCOPE_FILES_MAX_ITEMS


def _task(action: str, file_path: str | None) -> ExecutionTask:
    return ExecutionTask(
        step="step", action=action, params=TaskParams(file_path=file_path)
    )


_TEST = _task("file.create", "tests/test_foo.py")


@pytest.mark.parametrize("workflow", ["code_modification", "coverage_remediation"])
def test_a_workflow_that_follows_its_plan_is_accepted(workflow: str) -> None:
    refuse_workflow(workflow)


def test_a_workflow_that_ignores_its_plan_is_refused_with_the_ones_to_use() -> None:
    with pytest.raises(PlanConversionRefused, match="code_modification") as refusal:
        refuse_workflow("refactor_modularity")
    assert "refactor_modularity" in str(refusal.value)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for name in ("src/foo.py", "tests/foo/test_generated.py", "tests/test_foo.py"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    return tmp_path


def test_a_source_change_with_its_test_is_accepted(repo: Path) -> None:
    check_order_plan(
        [_task("file.edit", "src/foo.py"), _TEST],
        workflow_type="code_modification",
        repo_root=repo,
    )


def test_a_source_change_needs_no_step_for_a_test(repo: Path) -> None:
    plan = [_task("file.edit", "src/foo.py")]
    check_order_plan(plan, workflow_type="code_modification", repo_root=repo)
    assert changed_sources([_TEST, *plan]) == ["src/foo.py"]
    assert changed_sources([_TEST]) == []


def test_the_independent_test_counts_as_a_file(repo: Path) -> None:
    files = [f"src/file_{i}.py" for i in range(_SCOPE_FILES_MAX_ITEMS)]
    plan = [_task("file.create", path) for path in files]
    check_order_plan(plan[1:], workflow_type="code_modification", repo_root=repo)
    with pytest.raises(PlanConversionRefused, match="its test included"):
        check_order_plan(plan, workflow_type="code_modification", repo_root=repo)


def test_a_file_made_earlier_in_the_plan_may_be_edited(repo: Path) -> None:
    check_order_plan(
        [_task("file.create", "src/new.py"), _task("file.edit", "src/new.py"), _TEST],
        workflow_type="code_modification",
        repo_root=repo,
    )


def test_the_planner_is_told_the_test_files_that_exist(repo: Path) -> None:
    note = order_planning_note(
        "In src/foo.py, do x. Also src/foo.py and src/gone.py.", repo
    )
    line = "- Test files of src/foo.py: tests/foo/test_generated.py, tests/test_foo.py"
    assert note.count(line) == 1
    assert "src/gone.py" not in note
    # The list tells what exists, not what to change (#1745).
    assert "not automatically one to change" in note.split(line)[1]


def test_the_rules_are_looked_up_for_the_same_files(repo: Path) -> None:
    assert order_target_files("In src/foo.py and src/gone.py, do x.", repo) == [
        "src/foo.py",
        "tests/foo/test_generated.py",
        "tests/test_foo.py",
    ]
    assert order_target_files("Do x.", repo) == []


def test_without_a_list_nothing_is_said_about_it(repo: Path) -> None:
    assert "listed" not in order_planning_note("Do x.", repo)


def test_the_first_real_order_gets_the_test_file_it_missed() -> None:
    """Run 4751f546 edited tests/will/phases/test_sandbox_validation_phase.py."""
    root = Path(__file__).resolve().parents[3]
    note = order_planning_note("Fix src/will/phases/sandbox_validation_phase.py.", root)
    assert "tests/will/phases/sandbox_validation_phase/test_generated.py" in note


@pytest.mark.parametrize(
    ("plan", "why"),
    [
        ([], "empty"),
        ([_task("file.edit", None), _TEST], "names no file"),
        ([_task("file.delete", "src/foo.py"), _TEST], "file.delete"),
        ([_task("fix.format", "src/foo.py"), _TEST], "fix.format"),
        ([_task("file.edit", "../outside.py"), _TEST], "leaves the repository"),
        ([_task("file.edit", "/etc/passwd"), _TEST], "leaves the repository"),
        ([_task("file.edit", "tests/test_gone.py")], "does not exist: tests/test_gone"),
    ],
)
def test_a_plan_that_cannot_be_one_patch_is_refused(
    plan: list[ExecutionTask], why: str, repo: Path
) -> None:
    with pytest.raises(PlanConversionRefused, match=why):
        check_order_plan(plan, workflow_type="code_modification", repo_root=repo)


def test_too_many_files_are_refused_with_the_true_count(repo: Path) -> None:
    count = _SCOPE_FILES_MAX_ITEMS + 5  # one of them is the independent test
    plan = [_task("file.create", f"src/file_{i}.py") for i in range(count - 1)]
    with pytest.raises(PlanConversionRefused, match=str(count)):
        check_order_plan(plan, workflow_type="code_modification", repo_root=repo)
