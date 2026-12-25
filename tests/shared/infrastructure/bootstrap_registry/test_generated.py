from __future__ import annotations

from unittest.mock import MagicMock

from shared.infrastructure.bootstrap_registry import BootstrapRegistry


# ID: 0783368a-408e-44f4-a548-b34afa18d277
def test_BootstrapRegistry():
    factory = MagicMock(return_value="session-object")
    BootstrapRegistry.set_session_factory(factory)

    session = BootstrapRegistry.get_session()
    assert session == "session-object"
    factory.assert_called_once_with()

    BootstrapRegistry.set_repo_path(".")
    repo_path = BootstrapRegistry.get_repo_path()
    assert repo_path.is_absolute()
