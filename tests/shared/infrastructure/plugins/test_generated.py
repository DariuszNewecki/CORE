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
