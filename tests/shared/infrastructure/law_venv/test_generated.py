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


from unittest.mock import patch

from shared.infrastructure.law_venv import check_law_venv


# ID: 6415dc6e-24ca-4789-9f34-1cbe9454e4e5
def test_check_law_venv(tmp_path):
    status_path = tmp_path / "status.json"
    releases = tmp_path / "releases"
    venv = tmp_path / "venv"

    live = "core-1.0.0"
    wheel_hash = "abcdef1234567890"

    release_json = {"wheel_sha256": wheel_hash}
    venv_record = {"sha": "core-1.0.0-sha", "wheel_sha256": wheel_hash}

    # ID: bfb8c45e-3620-462e-96d9-397ed9287f74
    def fake_json(path):
        if path == status_path:
            return {"live": live}
        if path == releases / live / "venv" / "core-release.json":
            return release_json
        if path == venv / "core-release.json":
            return venv_record
        raise OSError(f"unexpected path: {path}")

    with (
        patch("shared.infrastructure.law_venv._json", side_effect=fake_json),
        patch(
            "shared.infrastructure.law_venv._venv_wheel_hash", return_value=wheel_hash
        ),
        patch.object(type(status_path), "exists", return_value=True),
    ):
        result = check_law_venv(status_path=status_path, releases=releases, venv=venv)

    assert result.applies is True
    assert result.live_sha == live
    assert result.venv_sha == "core-1.0.0-sha"
