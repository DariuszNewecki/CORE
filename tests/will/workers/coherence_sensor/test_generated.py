"""What the coherence sensor does with a look, without a database.

Whether the query finds anything is not shown here: that is tested on a database
in tests/will/workers/test_coherence_sensor_returning_faults.py.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from body.services.returning_faults import ReturningFault, ReturningFaults


# ID: 64904dd2-75d3-4019-beae-6aef4b89750f
async def test_CoherenceSensorWorker_run() -> None:
    from will.workers.coherence_sensor import CoherenceSensorWorker

    worker = CoherenceSensorWorker(declaration_name="coherence_sensor")
    worker.post_heartbeat = AsyncMock()
    worker.post_artifact_finding = AsyncMock()
    worker.post_report = AsyncMock()

    at = datetime(2027, 1, 1, tzinfo=UTC)
    look = ReturningFaults(
        faults=[
            ReturningFault(
                subject="python::a.rule::src/a.py",
                cases=("keeps_returning",),
                times_returned=2,
                first_returned_at=at,
                last_returned_at=at,
                rule="a.rule",
                file_path="src/a.py",
                proposal_id=None,
            )
        ],
        subjects_seen=7,
        repairs_seen=3,
        repairs_waiting=1,
    )
    blackboard = MagicMock()
    blackboard.fetch_latest_finding_payloads = AsyncMock(return_value={})
    blackboard.fetch_open_findings = AsyncMock(return_value=[])
    blackboard.adjudicate_indeterminate_findings = AsyncMock()
    registry = MagicMock()
    registry.get_blackboard_service = AsyncMock(return_value=blackboard)
    registry.session.return_value.__aenter__ = AsyncMock()
    registry.session.return_value.__aexit__ = AsyncMock(return_value=False)

    with (
        patch("body.services.service_registry.service_registry", registry),
        patch("will.workers.coherence_sensor.GitService"),
        patch(
            "body.services.returning_faults.find_returning_faults",
            AsyncMock(return_value=look),
        ),
    ):
        await worker.run()

    worker.post_heartbeat.assert_awaited_once()
    worker.post_artifact_finding.assert_awaited_once()
    post = worker.post_artifact_finding.await_args.kwargs
    assert post["resolution_mechanism"] == "human"
    assert post["payload"]["message"] == "a.rule in src/a.py came back 2 times."
    report = worker.post_report.await_args.kwargs["payload"]
    assert report == {
        "subjects_looked_at": 7,
        "repairs_looked_at": 3,
        "repairs_not_arrived": 1,
        "returning": 1,
        "posted": 1,
        "closed": 0,
    }


# ID: 06dabee6-9008-4029-a396-19b3d5f7ea06
def test_CoherenceSensorWorker() -> None:
    from will.workers.coherence_sensor import CoherenceSensorWorker

    with (
        patch(
            "will.workers.coherence_sensor.Worker.__init__", return_value=None
        ) as mock_super_init,
        patch("will.workers.coherence_sensor.strict_yaml_processor") as mock_yaml,
    ):
        mock_yaml.load_strict.return_value = {"coherence_lookback_seconds": 3600}

        worker = CoherenceSensorWorker.__new__(CoherenceSensorWorker)
        worker._declaration = {
            "mandate": {
                "scope": {
                    "artifact_type": ["python"],
                    "rule_namespace": "coherence.incoherence",
                }
            }
        }
        # re-run __init__ with the patched declaration
        CoherenceSensorWorker.__init__(worker)

        result = worker._load_lookback_seconds()

        assert result == 3600
        mock_super_init.assert_called_once()
