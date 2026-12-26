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
