# tests/will/agents/test_order_step_reading.py
"""How a planned step is read before the code is written (#1728)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from shared.models.execution_models import ExecutionTask, TaskParams
from will.agents.base_planner import parse_and_validate_plan
from will.agents.code_generation.pattern_validator import PatternValidator


def _step(text: str, path: str) -> dict:
    return {"step": text, "action": "file.edit", "params": {"file_path": path}}


def test_a_step_that_only_mentions_reading_stays_in_the_plan() -> None:
    plan = parse_and_validate_plan(
        json.dumps(
            {
                "plan": [
                    _step("Read the phase", "src/a.py"),
                    _step("Take the key nothing read before", "src/b.py"),
                ]
            }
        )
    )
    assert [task.params.file_path for task in plan] == ["src/b.py"]


@pytest.mark.parametrize(
    ("path", "is_test"),
    [
        ("src/will/phases/sandbox_validation_phase.py", False),
        ("src/will/test_generation/sandbox.py", False),
        ("tests/will/phases/test_sandbox_validation_phase.py", True),
    ],
)
def test_a_source_step_that_mentions_tests_is_not_a_test(
    path: str, is_test: bool
) -> None:
    task = ExecutionTask(
        step="Take the test files from the plan",
        action="file.edit",
        params=TaskParams(file_path=path),
    )
    pattern = PatternValidator(MagicMock()).infer_pattern_id(task)
    assert (pattern == "test_file") is is_test
