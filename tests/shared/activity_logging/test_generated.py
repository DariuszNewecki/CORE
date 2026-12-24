from __future__ import annotations


# ID: 72550a35-164d-4ab0-940f-61bb7e010e0f
def test_ActivityRun():
    from shared.activity_logging import ActivityRun

    run = ActivityRun(workflow_id="wf-123", run_id="run-456")

    assert run.workflow_id == "wf-123"
    assert run.run_id == "run-456"


from unittest.mock import patch

from shared.activity_logging import new_activity_run


# ID: 016e6cb0-6691-4731-961c-cffbd3d781df
def test_new_activity_run():
    fake_uuid = "00000000-0000-0000-0000-000000000000"
    with patch("shared.activity_logging.uuid.uuid4", return_value=fake_uuid):
        run = new_activity_run("workflow-123")

    assert run.workflow_id == "workflow-123"
    assert run.run_id == fake_uuid
