from __future__ import annotations

from unittest.mock import MagicMock

from shared.workers.schedule import worker_liveness


# ID: 883f8306-5789-4712-9342-f14dd09af3ef
def test_worker_liveness():
    state = MagicMock()
    state.on_demand_uuids = {"on-demand-worker"}
    state.active_uuids = {"alive-worker", "idle-worker", "overdue-worker", "new-worker"}
    state.thresholds = {"idle-worker": 600.0}
    state.fallback_sec = 300.0

    # On-demand worker is never overdue
    assert (
        worker_liveness("on-demand-worker", None, state, recent_sec=60.0) == "on_demand"
    )

    # Row with no active declaration is retired
    assert worker_liveness("unknown-worker", 10.0, state, recent_sec=60.0) == "retired"

    # Active worker that has never reported is overdue
    assert worker_liveness("new-worker", None, state, recent_sec=60.0) == "overdue"

    # Active worker reported within the recent window is alive
    assert worker_liveness("alive-worker", 30.0, state, recent_sec=60.0) == "alive"

    # Quiet longer than recent_sec but within its own schedule is idle
    assert worker_liveness("idle-worker", 300.0, state, recent_sec=60.0) == "idle"

    # Past its own schedule is overdue
    assert (
        worker_liveness("overdue-worker", 1000.0, state, recent_sec=60.0) == "overdue"
    )


from unittest.mock import patch

from shared.workers.schedule import load_worker_schedule_state


# ID: 407f65a6-db91-46d7-829a-1001d98fe5fa
def test_load_worker_schedule_state():
    repo = MagicMock()
    repo.list_workers.return_value = ["worker-a", "worker-b"]
    repo.load_worker.side_effect = lambda worker_id: {
        "metadata": {"status": "active"},
        "identity": {"uuid": f"uuid-{worker_id}"},
        "mandate": {"schedule": {"max_interval": 30, "glide_off": 10}},
    }

    with patch("shared.workers.schedule.resolve_launch", return_value="continuous"):
        state = load_worker_schedule_state(intent_repo=repo)

    assert state.thresholds == {"uuid-worker-a": 40, "uuid-worker-b": 40}
    assert state.active_uuids == frozenset({"uuid-worker-a", "uuid-worker-b"})
    assert state.on_demand_uuids == frozenset()
    assert repo.list_workers.call_count == 1
    assert repo.load_worker.call_count == 2


from shared.workers.schedule import WorkerScheduleState


# ID: f17f84c2-9304-4f22-b59b-75933fc8474c
def test_WorkerScheduleState():
    state = WorkerScheduleState(
        thresholds={"uuid-1": 300},
        active_uuids=frozenset(["uuid-1", "uuid-2"]),
        fallback_sec=120,
        on_demand_uuids=frozenset(["uuid-3"]),
    )

    assert state.thresholds == {"uuid-1": 300}
    assert state.active_uuids == frozenset(["uuid-1", "uuid-2"])
    assert state.fallback_sec == 120
    assert state.on_demand_uuids == frozenset(["uuid-3"])

    default_state = WorkerScheduleState(
        thresholds={},
        active_uuids=frozenset(),
        fallback_sec=60,
    )
    assert default_state.on_demand_uuids == frozenset()
