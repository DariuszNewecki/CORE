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


from unittest.mock import MagicMock, patch


# ID: 4d433ffb-a0e1-42b6-a0ae-b3cc0307c7e7
def test_compute_code_identity():
    from shared.infrastructure.code_identity import compute_code_identity

    git = MagicMock()
    git.hash_working_paths.return_value = "abc123"

    with patch(
        "shared.infrastructure.code_identity.law_digest", return_value="digest-value"
    ) as mock_law_digest:
        result = compute_code_identity(git)

    assert result == "digest-value"
    git.hash_working_paths.assert_called_once_with("src")
    mock_law_digest.assert_called_once_with("abc123")


from pathlib import Path

from shared.infrastructure.code_identity import (
    RELEASE_METADATA_NAME,
    release_metadata_path,
)


# ID: fb9a8839-3c46-4c01-b75a-53be34a2e409
def test_release_metadata_path():
    with patch("shared.infrastructure.code_identity.sys.prefix", "/opt/venv"):
        result = release_metadata_path()

    assert result == Path("/opt/venv") / RELEASE_METADATA_NAME
    assert result.name == RELEASE_METADATA_NAME
    assert isinstance(result, Path)


import json

from shared.infrastructure.code_identity import read_release_identity


# ID: 6da84210-96e3-4497-b799-df2b0b483a16
def test_read_release_identity():
    sha = "a" * 40
    wheel_sha = "b" * 64
    payload = {"sha": sha, "wheel_sha256": wheel_sha}

    mock_path = MagicMock(spec=Path)
    mock_path.read_text.return_value = json.dumps(payload)

    result = read_release_identity(mock_path)

    assert result == f"release:{sha}:{wheel_sha}"
    mock_path.read_text.assert_called_once_with(encoding="utf-8")


from shared.infrastructure.code_identity import capture_loaded_code_identity


# ID: 485b07ad-2b3e-4876-a071-45ce34b26415
def test_capture_loaded_code_identity(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    metadata = tmp_path / "release_metadata.json"

    with (
        patch(
            "shared.infrastructure.code_identity.release_metadata_path",
            return_value=metadata,
        ),
        patch(
            "shared.infrastructure.code_identity.GitService",
        ) as mock_git_service_cls,
        patch(
            "shared.infrastructure.code_identity.compute_code_identity",
            return_value="abc123identity",
        ) as mock_compute,
    ):
        mock_git = MagicMock()
        mock_git_service_cls.return_value = mock_git

        result = capture_loaded_code_identity(repo_root)

    assert result == "abc123identity"
    mock_git_service_cls.assert_called_once_with(repo_root)
    mock_compute.assert_called_once_with(mock_git)


from shared.infrastructure.code_identity import loaded_code_identity


# ID: 7831eaab-d516-40d2-be14-35ba7f4a65c8
def test_loaded_code_identity():
    with patch("shared.infrastructure.code_identity._ProcessIdentity") as mock_identity:
        mock_identity.loaded_identity = "abc123"
        assert loaded_code_identity() == "abc123"


from shared.infrastructure.code_identity import code_drift


# ID: 5fab2222-2e13-4046-a496-e1b3edeb049b
def test_code_drift():
    fake_loaded = {"hash": "abc123"}
    fake_disk = {"hash": "abc123"}
    fake_git = MagicMock()

    with (
        patch(
            "shared.infrastructure.code_identity._ProcessIdentity", create=True
        ) as process_identity,
        patch(
            "shared.infrastructure.code_identity.compute_code_identity",
            return_value=fake_disk,
        ) as mock_compute,
        patch(
            "shared.infrastructure.code_identity.time.monotonic", return_value=1000.0
        ),
    ):
        process_identity.captured = True
        process_identity.cached = None
        process_identity.cached_at = 0.0
        process_identity.loaded_identity = fake_loaded
        process_identity.git = fake_git
        process_identity.release = False
        process_identity.capture_error = None

        result = code_drift(use_cache=False)

    assert result.state == "match"
    mock_compute.assert_called_once_with(fake_git)



from shared.infrastructure.code_identity import reset_process_identity


# ID: ba0b41b2-6cb8-46be-a36b-5b6c9d490388
def test_reset_process_identity():
    import shared.infrastructure.code_identity as mod

    identity = mod._ProcessIdentity
    identity.captured = True
    identity.release = True
    identity.git = "abc123"
    identity.loaded_identity = "some-id"
    identity.capture_error = "boom"
    identity.cached = "cached-value"
    identity.cached_at = 123.45

    reset_process_identity()

    assert identity.captured is False
    assert identity.release is False
    assert identity.git is None
    assert identity.loaded_identity is None
    assert identity.capture_error is None
    assert identity.cached is None
    assert identity.cached_at == 0.0
