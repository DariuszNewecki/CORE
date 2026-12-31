# tests/will/autonomy/test_plan_to_proposal.py
"""Which orders and plans can become a proposal (#1728).

Fail-closed: whatever cannot be one patch of files CORE writes is refused
with its reason, before the code is paid for.
"""

from __future__ import annotations

import pytest

from shared.models.execution_models import ExecutionTask, TaskParams
from will.autonomy.plan_to_proposal import (
    PlanConversionRefused,
    check_order_plan,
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


def test_a_source_change_with_its_test_is_accepted() -> None:
    check_order_plan(
        [_task("file.edit", "src/foo.py"), _TEST], workflow_type="code_modification"
    )


@pytest.mark.parametrize(
    ("plan", "why"),
    [
        ([], "empty"),
        ([_task("file.edit", None), _TEST], "names no file"),
        ([_task("file.delete", "src/foo.py"), _TEST], "file.delete"),
        ([_task("fix.format", "src/foo.py"), _TEST], "fix.format"),
        ([_task("file.edit", "../outside.py"), _TEST], "leaves the repository"),
        ([_task("file.edit", "/etc/passwd"), _TEST], "leaves the repository"),
        ([_task("file.edit", "src/foo.py")], "no step for a test"),
    ],
)
def test_a_plan_that_cannot_be_one_patch_is_refused(
    plan: list[ExecutionTask], why: str
) -> None:
    with pytest.raises(PlanConversionRefused, match=why):
        check_order_plan(plan, workflow_type="code_modification")


def test_too_many_files_are_refused_with_the_true_count() -> None:
    count = _SCOPE_FILES_MAX_ITEMS + 5
    plan = [_task("file.edit", f"src/file_{i}.py") for i in range(count)]
    with pytest.raises(PlanConversionRefused, match=str(count)):
        check_order_plan(plan, workflow_type="code_modification")
