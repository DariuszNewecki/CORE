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
