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
