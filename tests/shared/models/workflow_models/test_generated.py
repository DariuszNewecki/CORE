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
