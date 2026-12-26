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
