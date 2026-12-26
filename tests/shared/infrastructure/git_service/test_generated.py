from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 2c402d07-3355-4626-ba06-dbae456156e6
def test_autonomous_identity(monkeypatch):
    from shared.infrastructure.git_service import autonomous_identity

    fake_cfg = MagicMock()
    fake_cfg.autonomous_author_name = "CORE Bot"
    fake_cfg.autonomous_author_email = "core@example.com"

    with patch("shared.infrastructure.git_service._CFG_GIT", fake_cfg):
        name, email = autonomous_identity()

    assert name == "CORE Bot"
    assert email == "core@example.com"


from shared.infrastructure.git_service import producer_identity


# ID: d32bab5d-929b-4b0a-863a-bbe06136dfca
def test_producer_identity():
    fake_cfg = type(
        "GitCfg",
        (),
        {"autonomous_author_email": "core@core.invalid"},
    )()

    with patch("shared.infrastructure.git_service._CFG_GIT", fake_cfg):
        name, email = producer_identity("Claude Sonnet 4.5")

    assert name == "Claude Sonnet 4.5"
    assert email == "claude-sonnet-4.5@core.invalid"


from shared.infrastructure.git_service import StagingContaminationError


# ID: 1cd4e406-859c-4684-bced-73b4a2c9793e
def test_StagingContaminationError():
    error = StagingContaminationError("unexpected staged paths")

    assert isinstance(error, RuntimeError)
    assert str(error) == "unexpected staged paths"


from pathlib import Path

from shared.infrastructure.git_service import GitService


# ID: d1b20ab7-576c-4095-9d2a-e0af254b4353
def test_GitService(tmp_path):
    repo = GitService(tmp_path)
    assert repo.repo_path == Path(tmp_path).resolve()

    fake_result = MagicMock()
    fake_result.stdout = "abc123\n"
    with patch("subprocess.run", return_value=fake_result) as mock_run:
        branch = repo.get_current_branch()

    assert branch == "abc123"
    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0][0] == "git"
    assert args[0][-3:] == ["rev-parse", "--abbrev-ref", "HEAD"]
    assert kwargs["cwd"] == repo.repo_path
    assert kwargs["check"] is True


# ID: 4e421ca7-7394-4c74-8de5-260251a21fcb
def test_GitService_init(tmp_path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    service = GitService(repo_path)
    service._run_command = MagicMock()

    target = Path("/some/new/repo")

    service.init(target)

    service._run_command.assert_called_once_with(["init"], cwd=target)
