from __future__ import annotations

from shared.infrastructure.law_venv import LawVenvState


# ID: 3c14bf5a-8ea3-4e88-91d0-c4e950128480
def test_LawVenvState():
    state = LawVenvState(
        applies=True, problem=None, live_sha="abc123", venv_sha="abc123"
    )

    assert state.applies is True
    assert state.problem is None
    assert state.live_sha == "abc123"
    assert state.venv_sha == "abc123"

    default_state = LawVenvState(applies=False)
    assert default_state.applies is False
    assert default_state.problem is None
    assert default_state.live_sha is None
    assert default_state.venv_sha is None
