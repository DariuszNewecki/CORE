from __future__ import annotations

from shared.infrastructure.code_identity import CodeDrift


# ID: 7e743eba-f1c6-4985-b50e-fa74d03f8402
def test_CodeDrift():
    # Happy path: states "stale" and "unknown" suspend autonomy
    drift_stale = CodeDrift(state="stale")
    assert drift_stale.suspends_autonomy is True

    drift_unknown = CodeDrift(state="unknown")
    assert drift_unknown.suspends_autonomy is True

    # Non-suspending states
    for state in ("inactive", "match", "release"):
        drift = CodeDrift(state=state)
        assert drift.suspends_autonomy is False

    # Optional fields remain untouched by the property
    drift = CodeDrift(
        state="unknown",
        loaded_identity="abc123",
        disk_identity="def456",
        reason="disk differs",
    )
    assert drift.suspends_autonomy is True
    assert drift.reason == "disk differs"




# ID: 45fa4151-5e78-4ddd-aa00-dc30a378c684
def test_CodeDrift_suspends_autonomy() -> None:
    drift = CodeDrift(state="stale")
    assert drift.suspends_autonomy is True

    drift = CodeDrift(state="unknown")
    assert drift.suspends_autonomy is True

    drift = CodeDrift(state="fresh")
    assert drift.suspends_autonomy is False
