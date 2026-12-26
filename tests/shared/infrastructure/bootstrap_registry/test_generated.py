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


from unittest.mock import patch


# ID: d343d7c0-1def-4ea4-9399-213f3c90fc8b
def test_BootstrapRegistry_set_session_factory():
    factory = MagicMock()
    with patch.object(BootstrapRegistry, "_session_factory", None):
        BootstrapRegistry.set_session_factory(factory)
        assert BootstrapRegistry._session_factory is factory


# ID: 81e860c6-d723-46db-823b-39098378c65b
def test_BootstrapRegistry_set_repo_path(tmp_path, monkeypatch):
    target = tmp_path / "repo"
    target.mkdir()
    monkeypatch.setattr(BootstrapRegistry, "_repo_path", None, raising=False)

    BootstrapRegistry.set_repo_path(target)

    assert BootstrapRegistry._repo_path == target.resolve()


# ID: ff2513da-822f-4ddf-a19d-721a5c6db9b7
def test_BootstrapRegistry_get_session():
    fake_session = MagicMock(name="fake_session")
    fake_factory = MagicMock(return_value=fake_session)

    with patch.object(BootstrapRegistry, "_session_factory", fake_factory):
        session = BootstrapRegistry.get_session()

        assert session is fake_session
        fake_factory.assert_called_once_with()


from pathlib import Path


# ID: 74e8c6bd-b1dc-4b1c-a60c-cd7c4c4d8da0
def test_BootstrapRegistry_get_repo_path():
    # ID: a844f8de-6915-4655-a704-6368d644d4fa
    class DummyRegistry(BootstrapRegistry):
        _repo_path = Path("/tmp/example_repo")

    result = DummyRegistry.get_repo_path()
    assert result == Path("/tmp/example_repo")

    # ID: f44105c8-6ab0-4a65-bc4b-e31f8306d310
    class FallbackRegistry(BootstrapRegistry):
        _repo_path = None

    with patch.object(Path, "cwd", return_value=Path("/tmp/current")):
        fallback_result = FallbackRegistry.get_repo_path()
    assert fallback_result == Path("/tmp/current").resolve()
