from __future__ import annotations


# ID: 72550a35-164d-4ab0-940f-61bb7e010e0f
def test_ActivityRun():
    from shared.activity_logging import ActivityRun

    run = ActivityRun(workflow_id="wf-123", run_id="run-456")

    assert run.workflow_id == "wf-123"
    assert run.run_id == "run-456"
