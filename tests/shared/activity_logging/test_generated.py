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


from types import SimpleNamespace
from unittest.mock import MagicMock

from shared.activity_logging import log_activity


# ID: 925d3e4d-763a-4479-8d63-9287a2569237
def test_log_activity():
    run = SimpleNamespace(workflow_id="wf-1", run_id="run-2")

    mock_logger = MagicMock()
    with patch("shared.activity_logging.logger", mock_logger):
        log_activity(
            run,
            event="phase:check",
            status="info",
            message="checking things",
            details={"count": 3},
        )

    mock_logger.debug.assert_called_once()
    args, kwargs = mock_logger.debug.call_args
    assert args[0] == "checking things"
    assert kwargs["extra"]["activity"] == {
        "workflow_id": "wf-1",
        "run_id": "run-2",
        "event": "phase:check",
        "status": "info",
        "message": "checking things",
        "details": {"count": 3},
    }


from shared.activity_logging import activity_run


# ID: 761f7991-d9de-493e-b90d-87566e164a4c
def test_activity_run():
    fake_run = MagicMock()
    fake_run.run_id = "run-123"

    with (
        patch(
            "shared.activity_logging.new_activity_run", return_value=fake_run
        ) as mock_new_run,
        patch("shared.activity_logging.log_activity") as mock_log_activity,
        patch("shared.activity_logging._current_run_id") as mock_ctx,
    ):
        mock_ctx.set.return_value = "token-abc"

        with activity_run("check.audit", details={"foo": "bar"}) as run:
            assert run is fake_run

    mock_new_run.assert_called_once_with("check.audit")

    # workflow_start logged on entry
    start_call = mock_log_activity.call_args_list[0]
    assert start_call.kwargs["event"] == "workflow_start"
    assert start_call.kwargs["status"] == "start"
    assert start_call.kwargs["details"] == {"foo": "bar"}

    # workflow_complete logged on successful exit
    complete_call = mock_log_activity.call_args_list[-1]
    assert complete_call.kwargs["event"] == "workflow_complete"
    assert complete_call.kwargs["status"] == "ok"
    assert "duration_sec" in complete_call.kwargs["details"]

    # context var set and reset properly
    mock_ctx.set.assert_called_once_with("run-123")
    mock_ctx.reset.assert_called_once_with("token-abc")
