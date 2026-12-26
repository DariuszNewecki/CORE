from __future__ import annotations

from pathlib import Path

from shared.infrastructure.plugins import InstalledPlugin


# ID: b813dc3a-51df-4945-a326-2239973ca268
def test_InstalledPlugin():
    plugin = InstalledPlugin(
        name="demo",
        version="1.2.3",
        core_engine_api=">=1.0",
        root=Path("/tmp/demo"),
        engines=(type("Engine", (), {}),),
        catalogs=Path("/tmp/demo/catalogs"),
        packs=None,
        fingerprint="abc123",
    )

    assert plugin.label == "demo 1.2.3"


from unittest.mock import MagicMock


# ID: 557330fe-484a-4738-8388-55c574bd4a6f
def test_InstalledPlugin_label():
    plugin = InstalledPlugin(
        name="example-plugin",
        version="1.2.3",
        core_engine_api=MagicMock(),
        root=MagicMock(),
        engines=(),
        catalogs=(),
        packs=(),
        fingerprint="abc123",
    )

    result = plugin.label() if callable(plugin.label) else plugin.label
    assert result == "example-plugin 1.2.3"


from unittest.mock import patch

from shared.infrastructure.plugins import installed_plugins


# ID: 3eac24d4-a523-4ec0-8ef3-33bc6324bf31
def test_installed_plugins():
    ep_a = MagicMock()
    ep_a.name = "alpha"
    ep_b = MagicMock()
    ep_b.name = "beta"

    plugin_a = MagicMock(name="plugin_a")
    plugin_b = MagicMock(name="plugin_b")

    with (
        patch(
            "shared.infrastructure.plugins.importlib.metadata.entry_points",
            return_value=[ep_b, ep_a],
        ) as mock_entry_points,
        patch(
            "shared.infrastructure.plugins._dist_name",
            side_effect=lambda ep: {"alpha": "dist-a", "beta": "dist-b"}[ep.name],
        ),
        patch(
            "shared.infrastructure.plugins._load",
            side_effect=[plugin_a, plugin_b],
        ) as mock_load,
        patch("shared.infrastructure.plugins._log_loaded") as mock_log_loaded,
    ):
        result = installed_plugins(log=True)

    assert result == [plugin_a, plugin_b]
    mock_entry_points.assert_called_once_with(group="core.plugins")
    assert mock_load.call_count == 2
    assert mock_log_loaded.call_count == 2


from shared.infrastructure.plugins import PluginInspection


# ID: b085f92f-c122-49f4-b324-0236b6eddb59
def test_PluginInspection():
    plugin = MagicMock()
    inspection = PluginInspection(
        name="example-plugin",
        version="1.2.3",
        plugin=plugin,
        problems=(),
    )

    assert inspection.name == "example-plugin"
    assert inspection.version == "1.2.3"
    assert inspection.plugin is plugin
    assert inspection.problems == ()


from shared.infrastructure.plugins import inspect_plugin


# ID: ad8ef04e-427b-4324-9989-b2bedbc0d3d8
def test_inspect_plugin():
    entry_point = MagicMock()
    entry_point.name = "example"
    entry_point.dist = MagicMock()
    entry_point.dist.version = "1.2.3"

    with (
        patch(
            "shared.infrastructure.plugins.importlib.metadata.entry_points",
            return_value=[entry_point],
        ),
        patch("shared.infrastructure.plugins._dist_name", return_value="example"),
        patch(
            "shared.infrastructure.plugins._load", return_value=object()
        ) as mock_load,
    ):
        result = inspect_plugin("example")

    assert result is not None
    assert result.name == "example"
    assert result.version == "1.2.3"
    assert result.problems == ()
    mock_load.assert_called_once()


# ID: c611c4f0-ef00-4f41-aaf6-58d1e5f47f27
def test_load_meta_schema(tmp_path, monkeypatch):
    from unittest.mock import MagicMock, patch

    from shared.infrastructure.plugins import load_meta_schema

    meta_dir = tmp_path / "META"
    meta_dir.mkdir()
    schema_file = meta_dir / "format.json"
    schema_file.write_text('{"type": "object"}', encoding="utf-8")

    mock_repo = MagicMock()
    mock_repo.root = tmp_path

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_meta_schema("format.json")

    assert result == {"type": "object"}


import hashlib

from shared.infrastructure.plugins import fingerprint


# ID: c1e4e01d-3e41-4055-9d6e-06b958ba22cb
def test_fingerprint():
    contents = {
        "/tmp/fake/pkg/a.py": b"print('a')",
        "/tmp/fake/pkg/b.py": b"print('b')",
    }

    # ID: fc6ad179-3e33-4119-bf89-8e3af54ae61f
    def make_file(name: str) -> MagicMock:
        mock_file = MagicMock()
        mock_file.__str__.return_value = name
        mock_file.locate.return_value = f"/tmp/fake/{name}"
        return mock_file

    dist = MagicMock()
    dist.files = [make_file("pkg/a.py"), make_file("pkg/b.py")]

    # ID: 9c940e14-f5dd-41c5-85ea-268794f702db
    def fake_read_bytes(self):
        return contents[str(self)]

    with (
        patch("shared.infrastructure.plugins.Path.is_file", return_value=True),
        patch("shared.infrastructure.plugins.Path.read_bytes", new=fake_read_bytes),
    ):
        digest = fingerprint(dist)

    expected = hashlib.sha256()
    a_hash = hashlib.sha256(b"print('a')").hexdigest()
    b_hash = hashlib.sha256(b"print('b')").hexdigest()
    expected.update(f"pkg/a.py\0{a_hash}\n".encode())
    expected.update(f"pkg/b.py\0{b_hash}\n".encode())

    assert digest == "sha256:" + expected.hexdigest()
