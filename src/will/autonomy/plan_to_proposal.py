# src/will/autonomy/plan_to_proposal.py
"""Which orders and plans can become a proposal (ADR-160 D3, #1728).

An order's proposal carries the code CORE wrote, as one patch. This module
refuses what cannot get there: a workflow that does not follow its plan
(before any AI call), and a plan with a step that is not a file CORE writes
(before the code is paid for). Refusing is cheap; a proposal that understates
or drops a planned target is not.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from shared.exceptions import CoreError
from shared.infrastructure.intent.test_coverage_paths import (
    is_test_file,
    sibling_test_paths,
    source_to_test_path,
)
from shared.models.execution_models import ExecutionTask
from will.autonomy.proposal import _SCOPE_FILES_MAX_ITEMS


# ID: 182c6297-d0bc-49f8-b899-35647f371661
class PlanConversionRefused(CoreError):
    """This order or plan cannot become a proposal; the message says why."""


# `refactor_modularity` is not one of them: CodeGenerationPhase hands it to
# DeterministicSplitPlanner, which never looks at the planned steps.
_ORDER_WORKFLOWS = ("code_modification", "coverage_remediation")
_FILE_STEPS = ("file.create", "file.edit")

_SOURCE_FILE = re.compile(r"\bsrc/[\w./-]+\.py\b")

# Given to the planner with the goal of an order.
_PLANNING_NOTE = (
    "### This plan becomes one patch\n"
    f"- Use only these actions: {', '.join(_FILE_STEPS)}. Formatting, imports and "
    "ID comments are added afterwards, without a step.\n"
    "- One step per file. Describe in it everything that changes in that file.\n"
    "- file.edit is only for a file that exists; a new file is file.create.\n"
    "- Plan no step for new tests: another author writes the test of this order. A "
    "step under tests/ is only for an existing test that must change."
)
# Without this the planner made a step for every file on the list.
_NOT_A_TODO_LIST = (
    "- The test files are listed so that you know which exist. A listed file is not "
    "automatically one to change: plan a step for it only when the goal calls for a "
    "change in that file."
)


# ID: 5d0c7e62-94b1-4f3a-8a57-2be1c6f09d34
def files_named_in_order(goal: str, repo_root: Path) -> dict[str, list[str]]:
    """The source files *goal* names that exist, each with the test files it
    really has."""
    found: dict[str, list[str]] = {}
    for source in dict.fromkeys(_SOURCE_FILE.findall(goal)):
        if ".." in source or not (repo_root / source).is_file():
            continue
        governed = source_to_test_path(source)
        tests = [governed] if (repo_root / governed).is_file() else []
        found[source] = tests + sibling_test_paths(repo_root, source)
    return found


# ID: e8a3b1f4-6c2d-4d95-b07e-51f9a4c8d726
def order_target_files(goal: str, repo_root: Path) -> list[str]:
    """The files whose rules the planner needs. Empty when *goal* names none."""
    named = files_named_in_order(goal, repo_root)
    return [path for source, tests in named.items() for path in (source, *tests)]


# ID: f62424db-c3fc-4921-8260-393d7ca6a3c4
def order_planning_note(goal: str, repo_root: Path) -> str:
    """What the planner of an order is told besides the goal: the shape of the
    plan, and the test files the source files named in *goal* really have. The
    planner reads no files, and guessed a name that did not exist (#1731); nor is
    the list a list of work (#1745)."""
    named = files_named_in_order(goal, repo_root)
    lines = [_PLANNING_NOTE]
    for source, tests in named.items():
        lines.append(f"- Test files of {source}: {', '.join(tests) or 'none yet'}")
    if any(named.values()):
        lines.append(_NOT_A_TODO_LIST)
    return "\n".join(lines)


# ID: c141ae42-b907-4bc4-b176-59cc02935295
def changed_sources(tasks: list[ExecutionTask]) -> list[str]:
    """The planned files that are not tests, in the order of the plan. When there
    are any, the order gets an independent test."""
    paths = dict.fromkeys(str(task.params.file_path) for task in tasks)
    return [path for path in paths if not is_test_file(path)]


# ID: 0ab9d65a-3eb9-4c0e-b5a7-ed913d44365d
def refuse_workflow(workflow_type: str) -> None:
    """Raise PlanConversionRefused when an order cannot use this workflow."""
    if workflow_type not in _ORDER_WORKFLOWS:
        raise PlanConversionRefused(
            f"workflow {workflow_type!r} cannot become a proposal; "
            f"use one of: {', '.join(_ORDER_WORKFLOWS)}"
        )


# ID: 771e9a2a-3b86-420e-9f28-cf2cde49e5e9
def check_order_plan(
    tasks: list[ExecutionTask], *, workflow_type: str, repo_root: Path
) -> None:
    """Raise PlanConversionRefused when *tasks* cannot become one patch."""
    if not tasks:
        raise PlanConversionRefused("the plan is empty")

    files: set[str] = set()
    for number, task in enumerate(tasks, 1):
        path = task.params.file_path
        if task.action not in _FILE_STEPS:
            raise PlanConversionRefused(
                f"step {number} ({task.step!r}) uses {task.action!r}; a patch can "
                f"carry only {', '.join(_FILE_STEPS)}"
            )
        if not path:
            raise PlanConversionRefused(f"step {number} ({task.step!r}) names no file")
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise PlanConversionRefused(f"step {number} leaves the repository: {path}")
        if (
            task.action == "file.edit"
            and path not in files  # made by an earlier step
            and not (repo_root / path).is_file()
        ):
            raise PlanConversionRefused(
                f"step {number} edits a file that does not exist: {path}"
            )
        files.add(path)

    count = len(files) + bool(changed_sources(tasks))  # the independent test
    if count > _SCOPE_FILES_MAX_ITEMS:
        raise PlanConversionRefused(
            f"the plan changes {count} files, its test included; a proposal may "
            f"change at most {_SCOPE_FILES_MAX_ITEMS}"
        )
