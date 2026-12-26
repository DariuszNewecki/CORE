from __future__ import annotations

from shared.infrastructure.intent.pack_loader import LoadedPack


# ID: 0aeaf314-3045-423d-b5cb-85839313584f
def test_LoadedPack():
    pack = LoadedPack(
        pack_id="core-governance",
        version="1.0.0",
        title="Core Governance Pack",
        description="Baseline governance rules",
        level="standard",
        target_language="python",
        compatibility_floor="1.0.0",
        supersedes=None,
        rules=[
            {"id": "rule-001", "title": "First rule"},
            {"id": "rule-002", "title": "Second rule"},
            {"title": "Rule without id"},
        ],
        enforcement_mappings={
            "rule-001": {"enforcement": "block"},
        },
    )

    assert pack.pack_id == "core-governance"
    assert pack.version == "1.0.0"
    assert pack.level == "standard"
    assert pack.target_language == "python"
    assert pack.compatibility_floor == "1.0.0"
    assert pack.supersedes is None
    assert len(pack.rules) == 3
    assert pack.enforcement_mappings == {"rule-001": {"enforcement": "block"}}
    assert pack.rule_ids == {"rule-001", "rule-002"}


from types import SimpleNamespace


# ID: ae8f40f0-8c6b-42a0-8a26-13a0a9622622
def test_LoadedPack_rule_ids():
    rules = [
        {"id": "rule-1", "title": "First"},
        {"id": "rule-2"},
        {"title": "No id here"},
        {"id": "rule-3"},
    ]

    dummy = SimpleNamespace(rules=rules)
    result = LoadedPack.rule_ids.fget(dummy)

    assert result == {"rule-1", "rule-2", "rule-3"}


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.intent.pack_loader import PackLoader


# ID: db8c5da9-c994-427c-ae93-32d44476772e
def test_PackLoader(tmp_path: Path) -> None:
    pack_file = tmp_path / "core_baseline.yaml"
    pack_file.write_text("id: core_baseline\n")

    loaded_data = {
        "id": "core_baseline",
        "kind": "governance_pack",
        "version": "1.0.0",
        "title": "Core Baseline",
        "description": "Baseline governance pack",
        "level": "starter",
        "target_language": "python",
        "compatibility_floor": "0.1.0",
        "supersedes": None,
        "rules": ["rule-1"],
        "enforcement_mappings": {"rule-1": "enforcer-1"},
    }

    loader = PackLoader(tmp_path)

    with patch(
        "shared.infrastructure.intent.pack_loader.strict_yaml_processor.load_strict",
        return_value=loaded_data,
    ):
        pack_ids = loader.list_pack_ids()
        assert pack_ids == ["core_baseline"]

        pack = loader.load_pack("core_baseline")
        assert pack is not None
        assert pack.pack_id == "core_baseline"
        assert pack.version == "1.0.0"
        assert pack.title == "Core Baseline"
        assert pack.rules == ["rule-1"]
        assert pack.enforcement_mappings == {"rule-1": "enforcer-1"}

        all_packs = loader.load_all()
        assert len(all_packs) == 1
        assert all_packs[0].pack_id == "core_baseline"


from unittest.mock import MagicMock


# ID: 5402702d-74c4-4d2c-82bf-98621a28bd2e
def test_PackLoader_list_pack_ids(tmp_path: Path):
    pack_a = tmp_path / "alpha.yaml"
    pack_b = tmp_path / "beta.yaml"
    pack_a.write_text("id: alpha\n")
    pack_b.write_text("id: beta\n")

    fake_processor = MagicMock()
    fake_processor.load_strict.side_effect = [
        {"id": "alpha"},
        {"id": "beta"},
    ]

    loader = PackLoader(tmp_path)

    with patch(
        "shared.infrastructure.intent.pack_loader.strict_yaml_processor",
        fake_processor,
    ):
        result = loader.list_pack_ids()

    assert result == ["alpha", "beta"]
    assert fake_processor.load_strict.call_count == 2


# ID: 0aebf44b-69fe-43fe-adf6-55cee207ef3e
def test_PackLoader_load_pack(tmp_path: Path):
    pack_file = tmp_path / "pack.yaml"
    pack_file.write_text("id: example-pack\n")

    loader = PackLoader(tmp_path)
    loader._build = MagicMock(return_value="loaded-pack")

    with patch(
        "shared.infrastructure.intent.pack_loader.strict_yaml_processor.load_strict",
        return_value={"id": "example-pack"},
    ):
        result = loader.load_pack("example-pack")

    assert result == "loaded-pack"
    loader._build.assert_called_once()


# ID: b6fe8310-39a4-4ca9-8557-f7484e58faef
def test_PackLoader_load_all(tmp_path):
    pack_file = tmp_path / "sample.yaml"
    pack_file.write_text("kind: governance_pack\n")

    loader = PackLoader(tmp_path)
    expected_pack = MagicMock()
    loader._build = MagicMock(return_value=expected_pack)

    with patch(
        "shared.infrastructure.intent.pack_loader.strict_yaml_processor.load_strict",
        return_value={"kind": "governance_pack", "name": "sample"},
    ) as mock_load_strict:
        packs = loader.load_all()

    assert packs == [expected_pack]
    mock_load_strict.assert_called_once_with(pack_file)
    loader._build.assert_called_once()


import pytest

from shared.infrastructure.intent.pack_loader import PackIdCollisionError


# ID: 1a87301c-2b74-4970-9369-72585e1e99a3
def test_PackIdCollisionError():
    with pytest.raises(PackIdCollisionError) as exc_info:
        raise PackIdCollisionError("duplicate pack id 'core.pack' across registries")

    assert isinstance(exc_info.value, RuntimeError)
    assert "duplicate pack id" in str(exc_info.value)


from contextlib import contextmanager

from shared.infrastructure.intent.pack_loader import pack_sources


# ID: ce86f67e-fbf8-4bda-b441-318098d44de4
def test_pack_sources(tmp_path):
    core_dir = tmp_path / "core_packs"
    core_dir.mkdir()
    plugin_packs = tmp_path / "plugin_packs"
    plugin_packs.mkdir()

    @contextmanager
    # ID: 684004cc-68d5-4a55-a641-bc2c13b62362
    def fake_pack_registry_dir(repo_root):
        yield core_dir

    plugins = [
        SimpleNamespace(label="alpha", packs=plugin_packs),
        SimpleNamespace(label="beta", packs=None),
    ]

    with (
        patch(
            "shared.infrastructure.bundled_packs.pack_registry_dir",
            side_effect=fake_pack_registry_dir,
        ),
        patch(
            "shared.infrastructure.plugins.installed_plugins",
            return_value=plugins,
        ),
    ):
        with pack_sources(tmp_path) as sources:
            assert sources == [
                (f"pack registry {core_dir}", core_dir),
                ("plug-in alpha", plugin_packs),
            ]


from shared.infrastructure.intent.pack_loader import list_pack_ids_from_sources


# ID: 1cb40bed-63a9-468d-9616-9f8d2afeeb2f
def test_list_pack_ids_from_sources():
    with patch(
        "shared.infrastructure.intent.pack_loader._pack_owners",
        return_value={"zeta": ["a"], "alpha": ["b"], "mid": ["c"]},
    ):
        result = list_pack_ids_from_sources(Path("/tmp/repo"))

    assert result == ["alpha", "mid", "zeta"]


from shared.infrastructure.intent.pack_loader import load_pack_from_sources


# ID: 09b7cea8-4f6d-4981-bdba-e2fd91baceb8
def test_load_pack_from_sources(tmp_path):
    repo_root = tmp_path
    fake_pack = MagicMock()
    fake_pack.pack_id = "my-pack"

    @contextmanager
    # ID: d9e5d16c-6da6-4ca1-bdf4-e0a95c188ee8
    def fake_pack_sources(root):
        yield [("builtin", Path(root) / "builtin"), ("user", Path(root) / "user")]

    with (
        patch(
            "shared.infrastructure.intent.pack_loader.pack_sources",
            side_effect=fake_pack_sources,
        ),
        patch("shared.infrastructure.intent.pack_loader.PackLoader") as mock_loader_cls,
    ):
        builtin_loader = MagicMock()
        builtin_loader.list_pack_ids.return_value = ["other-pack"]
        user_loader = MagicMock()
        user_loader.list_pack_ids.return_value = ["my-pack", "another-pack"]
        user_loader.load_pack.return_value = fake_pack

        # ID: 50b9ceab-a05c-402f-ac3f-907c82a6d21e
        def loader_factory(directory):
            if directory.name == "builtin":
                return builtin_loader
            return user_loader

        mock_loader_cls.side_effect = loader_factory

        result = load_pack_from_sources("my-pack", repo_root)

    assert result is fake_pack
    user_loader.load_pack.assert_called_once_with("my-pack")
