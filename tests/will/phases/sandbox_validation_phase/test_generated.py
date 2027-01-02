from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.models.workflow_models import DetailedPlan, DetailedPlanStep
from will.phases.sandbox_validation_phase import SandboxValidationPhase


def _make_test_plan(file_path: str, code: str) -> dict:
    """Build a results dict carrying a DetailedPlan with one test-file step."""
    plan = DetailedPlan(
        goal="Add a test file",
        steps=[
            DetailedPlanStep(
                action="file.create",
                description="Create test file",
                params={"file_path": file_path, "code": code},
            )
        ],
    )
    return {"code_generation": {"detailed_plan": plan}}


# ID: e63d4dc2-5774-437b-8e88-f71aab6ed726
async def test_SandboxValidationPhase_execute():
    mock_context = MagicMock()
    mock_context.file_service = MagicMock()
    mock_context.git_service.repo_path = "/tmp/repo"

    # Sandbox result for a passing test file (run receives test_path as kwarg)
    sandbox_result = SimpleNamespace(
        passed=True,
        error=None,
        passed_tests=1,
        failed_tests=0,
    )

    with patch(
        "will.phases.sandbox_validation_phase.PytestSandboxRunner"
    ) as mock_runner_cls:
        mock_sandbox = MagicMock()
        mock_sandbox.run = AsyncMock(return_value=sandbox_result)
        mock_runner_cls.return_value = mock_sandbox

        phase = SandboxValidationPhase(mock_context)
        phase.sandbox = mock_sandbox

        ctx = MagicMock()
        ctx.results = _make_test_plan(
            "tests/test_example.py", "def test_x():\n    assert True\n"
        )

        result = await phase.execute(ctx)

    assert result.ok is True
    assert result.data["total_tests"] == 1
    assert result.data["passed"] == 1
    assert result.data["failed"] == 0
    assert len(result.data["results"]) == 1
    assert result.data["results"][0]["symbol_name"] == "tests/test_example.py"
    assert result.data["results"][0]["passed"] is True
    assert result.data["results"][0]["test_path"] == "tests/test_example.py"
    mock_sandbox.run.assert_awaited_once()
    _, kwargs = mock_sandbox.run.call_args
    assert kwargs["test_path"] == "tests/test_example.py"


@pytest.mark.asyncio
# ID: 91439db6-96ae-45da-ae5d-78b02fa330e4
async def test_SandboxValidationPhase():
    # Build a fake CoreContext with the attributes the constructor touches
    mock_context = MagicMock()
    mock_context.file_service = MagicMock()
    mock_context.git_service.repo_path = "/tmp/repo"

    phase = SandboxValidationPhase(mock_context)

    # Replace the sandbox runner with an async mock happy-path result
    sandbox_result = SimpleNamespace(
        passed=True,
        error=None,
        passed_tests=1,
        failed_tests=0,
    )
    phase.sandbox = MagicMock()
    phase.sandbox.run = AsyncMock(return_value=sandbox_result)

    # Workflow context with one test file in a real DetailedPlan
    ctx = MagicMock()
    ctx.results = _make_test_plan(
        "tests/test_foo.py", "def test_x():\n    assert True\n"
    )

    result = await phase.execute(ctx)

    assert result.name == "sandbox_validation"
    assert result.ok is True
    assert result.data["total_tests"] == 1
    assert result.data["passed"] == 1
    assert result.data["failed"] == 0
    assert len(result.data["results"]) == 1
    assert result.data["results"][0]["symbol_name"] == "tests/test_foo.py"
    assert result.data["results"][0]["test_path"] == "tests/test_foo.py"
    assert result.data["results"][0]["passed"] is True
    phase.sandbox.run.assert_awaited_once()
    _, kwargs = phase.sandbox.run.call_args
    assert kwargs["test_path"] == "tests/test_foo.py"
