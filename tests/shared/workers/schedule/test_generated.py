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
