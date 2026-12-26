from __future__ import annotations

from shared.infrastructure.intent.law_state import LawState


# ID: ff0559e3-0c94-42a4-8fc5-a4aca5c2e77b
def test_LawState():
    state = LawState(relationship="MATCH", head_sha="abc123")

    assert state.relationship == "MATCH"
    assert state.head_sha == "abc123"
    assert state.record_digest is None
    assert state.evaluated_digest is None
    assert state.drift_paths == []
    assert state.reason is None
