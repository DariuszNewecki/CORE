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
