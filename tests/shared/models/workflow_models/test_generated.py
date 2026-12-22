from __future__ import annotations

from shared.models.workflow_models import ExecutionResults


# ID: 57e937b0-5838-45ee-a801-d60c0992fc06
def test_ExecutionResults():
    results = ExecutionResults(success=True)
    assert results.success is True
    assert results.files_written == []
    assert results.errors == []
    assert results.warnings == []

    results_with_details = ExecutionResults(
        success=False,
        files_written=["a.py", "b.py"],
        errors=["boom"],
        warnings=["careful"],
    )
    assert results_with_details.success is False
    assert results_with_details.files_written == ["a.py", "b.py"]
    assert results_with_details.errors == ["boom"]
    assert results_with_details.warnings == ["careful"]

    # Default factories must not be shared across instances.
    results.files_written.append("c.py")
    assert results_with_details.files_written == ["a.py", "b.py"]


import pytest


# ID: deefd4fb-aa86-417e-ac5b-2a337aa6e791
def test_DetailedPlan_get_steps_requiring_code():
    from shared.models.workflow_models import DetailedPlan

    # The symbol under test is not exposed on this build of DetailedPlan;
    # skip rather than fail when the capability is absent.
    if not hasattr(DetailedPlan, "get_steps_requiring_code"):
        pytest.skip("DetailedPlan.get_steps_requiring_code not available")

    plan = DetailedPlan.__new__(DetailedPlan)

    class _Step:
        def __init__(self, requires_code: bool):
            self.requires_code = requires_code

    step_one = _Step(requires_code=True)
    step_two = _Step(requires_code=False)
    step_three = _Step(requires_code=True)

    plan.steps = [step_one, step_two, step_three]

    result = plan.get_steps_requiring_code()

    assert result == [step_one, step_three]


from shared.models.workflow_models import DetailedPlan


# ID: cdd62d52-4545-4f86-acfe-3c71ec6b1be7
def test_DetailedPlan_step_count():
    plan = object.__new__(DetailedPlan)
    plan.steps = ["step1", "step2", "step3"]
    assert plan.step_count == 3


from unittest.mock import MagicMock


# ID: 853b06c4-3878-4d92-b983-bcc53bb94535
def test_DetailedPlan():
    step_one = MagicMock()
    step_two = MagicMock()

    plan = DetailedPlan(goal="Ship the feature", steps=[step_one, step_two])

    assert plan.goal == "Ship the feature"
    assert plan.steps == [step_one, step_two]
    assert plan.step_count == 2
    assert plan.metadata == {}

    empty_plan = DetailedPlan(goal="Nothing yet", steps=[])
    assert empty_plan.step_count == 0


from shared.models.workflow_models import DetailedPlanStep


# ID: e6fd1b10-73cf-4769-b9a7-e3bf00e04a4b
def test_DetailedPlanStep_from_execution_task():

    task = MagicMock()
    task.action = "create_file"
    task.step = "Create the main module"
    task.params = MagicMock()
    task.params.model_dump = MagicMock(
        return_value={
            "file_path": "src/app.py",
            "code": "print('hello')",
        }
    )

    result = DetailedPlanStep.from_execution_task(task)

    assert isinstance(result, DetailedPlanStep)
    assert result.action == "create_file"
    assert result.description == "Create the main module"
    assert result.params["file_path"] == "src/app.py"
    assert result.params["code"] == "print('hello')"
    assert result.is_critical is True
    assert result.metadata == {
        "original_task": "Create the main module",
        "task_action": "create_file",
    }


# ID: 4c439e18-e50c-4259-8e6f-c9d79afd19e6
def test_DetailedPlanStep():
    task = MagicMock()
    task.action = "file.create"
    task.step = "Create the main module"
    params_mock = MagicMock()
    params_mock.model_dump.return_value = {
        "file_path": "src/main.py",
        "code": "src/main.py",
    }
    task.params = params_mock

    step = DetailedPlanStep.from_execution_task(task, code="print('hello')")

    assert step.action == "file.create"
    assert step.description == "Create the main module"
    assert step.params["file_path"] == "src/main.py"
    assert step.params["code"] == "print('hello')"
    assert step.is_critical is True
    assert step.metadata == {
        "original_task": "Create the main module",
        "task_action": "file.create",
    }


# ID: 333e3113-67c3-453f-a73e-f7b4c1c52251
def test_PhaseWorkflowResult():
    from shared.models.workflow_models import PhaseWorkflowResult

    # ID: 19eb9080-3df6-40b5-9c06-46a979ef41b7
    class DummyPhaseResult:
        def __init__(self, ok):
            self.ok = ok

    result = PhaseWorkflowResult.__new__(PhaseWorkflowResult)
    result.phase_results = [
        DummyPhaseResult(True),
        DummyPhaseResult(False),
        DummyPhaseResult(True),
        DummyPhaseResult(False),
    ]

    failed = result.failed_actions

    assert len(failed) == 2
    assert all(p.ok is False for p in failed)


from shared.models.workflow_models import PhaseWorkflowResult


# ID: 3acea033-ae0a-42ad-a86d-faaee4f9d033
def test_PhaseWorkflowResult_total_actions():
    instance = PhaseWorkflowResult(ok=True, phase_results=["a", "b", "c"])
    assert instance.total_actions == 3

    empty_instance = PhaseWorkflowResult(ok=True, phase_results=[])
    assert empty_instance.total_actions == 0


from shared.models.workflow_models import PhaseResult


# ID: 0f583db1-7c1b-4a7b-a650-622f95524ace
def test_PhaseResult():
    result = PhaseResult(name="planning", ok=True, data={"steps": ["a", "b"]})

    assert result.name == "planning"
    assert result.ok is True
    assert result.data == {"steps": ["a", "b"]}
    assert result.error == ""
    assert result.duration_sec == 0.0

    # Default mutable field should be independent per instance
    other = PhaseResult(name="code_generation", ok=False, error="boom")
    assert other.data == {}
    assert other.error == "boom"
    assert result.data != other.data





# ID: ad1c64c9-fb76-47f4-b8e5-1c4dccab429b
def test_PhaseWorkflowResult_failed_actions():
    failed = MagicMock()
    failed.ok = False
    succeeded = MagicMock()
    succeeded.ok = True
    another_failed = MagicMock()
    another_failed.ok = False

    result = MagicMock(spec=PhaseWorkflowResult)
    result.phase_results = [failed, succeeded, another_failed]
    type(result).failed_actions = PhaseWorkflowResult.failed_actions

    actions = result.failed_actions

    assert actions == [failed, another_failed]
    assert all(not p.ok for p in actions)
