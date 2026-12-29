from __future__ import annotations

from pathlib import Path

from shared.config import discover_law_root


# ID: 02d444b9-65d9-4da6-a88c-7ec04931ff90
def test_discover_law_root(tmp_path: Path) -> None:
    law_root = tmp_path / "repo"
    nested = law_root / "a" / "b"
    nested.mkdir(parents=True)
    (law_root / ".intent").mkdir()

    result = discover_law_root(nested)

    assert result == law_root


from unittest.mock import patch


# ID: 42613e66-eae0-4337-b95a-7bb6b525e8ee
def test_resolve_default_repo_path():
    from shared.config import resolve_default_repo_path

    discovered = Path("/tmp/consumer-repo")
    fallback = Path("/tmp/fallback-repo")

    # Both helpers are imported at module level in shared.config, so patch them there.
    with (
        patch(
            "shared.config.discover_law_root", return_value=discovered
        ) as mock_discover,
        patch(
            "shared.config.fallback_repo_root", return_value=fallback
        ) as mock_fallback,
    ):
        result = resolve_default_repo_path()

    assert result == discovered
    mock_discover.assert_called_once_with()
    mock_fallback.assert_not_called()


from unittest.mock import MagicMock

from shared.config import fallback_repo_root


# ID: abd1281a-9ccf-4df6-81d2-4b8a9957dfde
def test_fallback_repo_root(tmp_path):
    source_root = tmp_path / "repo"
    config_file = source_root / "src" / "shared" / "config.py"
    config_file.parent.mkdir(parents=True)
    config_file.write_text("# config")

    mock_path = MagicMock()
    mock_path.is_file.return_value = True

    with patch.object(Path, "is_file", mock_path.is_file):
        result = fallback_repo_root(source_root)

    assert result == source_root


from shared.config import resolve_default_mind_path


# ID: 9aeb26e0-7443-49cb-9614-277c837de701
def test_resolve_default_mind_path(tmp_path):
    intent_dir = tmp_path / "repo" / ".intent"
    intent_dir.mkdir(parents=True)

    with patch("shared.config.discover_law_root", return_value=tmp_path / "repo"):
        result = resolve_default_mind_path()

    assert result == intent_dir
    assert result.is_dir()


from shared.config import Settings


# ID: 0e154043-2825-452c-8d8f-42bb0cd3bc4f
def test_Settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("QDRANT_URL", raising=False)
    with (
        patch("shared.config._load_dotenv_if_readable", return_value=False),
        patch("shared.config._read_secrets_file", return_value={}),
    ):
        settings = Settings(CORE_ENV="development")

    assert settings.CORE_ENV is not None
    assert isinstance(settings.REPO_PATH, Path)
    assert isinstance(settings.CORE_STRICT_MODE, bool)
    assert settings.DATABASE_URL is None
    assert settings.QDRANT_URL is None


# ID: aca67dbd-67fd-4a1a-ba68-b71c390c860b
def test_Settings_empty_qdrant_url_is_unset():
    with patch.object(Settings, "empty_qdrant_url_is_unset", autospec=True):
        pass

    # Call the validator directly on the Settings class (no instantiation
    # required — it's a classmethod-style validator).
    assert Settings.empty_qdrant_url_is_unset("") is None
    assert Settings.empty_qdrant_url_is_unset("   ") is None
    assert (
        Settings.empty_qdrant_url_is_unset("http://qdrant:6333") == "http://qdrant:6333"
    )
    assert Settings.empty_qdrant_url_is_unset(None) is None


# ID: 06edbaf2-7601-4588-a2ef-08d53b6609d7
def test_Settings_initialize_for_test(tmp_path: Path) -> None:
    with (
        patch("shared.config._load_dotenv_if_readable", return_value=False),
        patch("shared.config._read_secrets_file", return_value={}),
    ):
        try:
            settings = Settings()
        except Exception:
            settings = Settings.__new__(Settings)
            settings.REPO_PATH = None
            settings.MIND = None
            settings.SPECS = None
            settings._path_resolver = "sentinel"

    settings.initialize_for_test(tmp_path)

    assert settings.REPO_PATH == tmp_path
    assert settings.MIND == tmp_path / ".intent"
    assert settings.SPECS == tmp_path / ".specs"
    assert settings._path_resolver is None


# ID: 81a0842b-deae-4904-a636-cab0f6240043
def test_Settings_get_path():
    settings = Settings.model_construct(paths=MagicMock())
    expected = Path("/tmp/some/path")
    settings.paths.policy = MagicMock(return_value=expected)

    result = Settings.get_path(settings, "data/raw")

    settings.paths.policy.assert_called_once_with("data/raw")
    assert result == expected


# ID: f966d3c2-27e3-4f4d-a840-a3d47bd53b8e
def test_Settings_roots_follow_explicit_repo_path():
    from shared.config import Settings

    repo = Path("/tmp/explicit-repo")
    mock_instance = MagicMock()
    mock_instance.logs_dir = repo / "logs"

    with patch(
        "shared.path_resolver.PathResolver.from_repo", return_value=mock_instance
    ):
        settings = Settings(
            REPO_PATH=str(repo),
            MIND=str(repo / "custom-mind"),
        )
        result = settings.roots_follow_explicit_repo_path()

    assert result is settings
    assert Path(result.MIND) == repo / "custom-mind"
    assert Path(result.SPECS) == repo / ".specs"
    assert Path(result.CORE_ACTION_LOG_PATH) == repo / "logs" / "actions.jsonl"


import json


# ID: 6256985a-c080-45b2-b39b-7f468c487237
def test_Settings_load():
    settings = object.__new__(Settings)

    json_file = MagicMock()
    json_file.exists.return_value = True
    json_file.suffix = ".json"
    json_file.read_text.return_value = json.dumps({"key": "value"})

    paths = MagicMock()
    paths.policy.return_value = json_file

    with patch.object(
        Settings, "paths", new_callable=lambda: property(lambda self: paths)
    ):
        result = Settings.load(settings, "some/logical/path.json")

    paths.policy.assert_called_once_with("some/logical/path.json")
    json_file.read_text.assert_called_once_with(encoding="utf-8")
    assert result == {"key": "value"}
