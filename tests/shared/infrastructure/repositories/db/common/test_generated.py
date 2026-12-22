from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from shared.infrastructure.repositories.db.common import load_policy


# ID: e671cdc1-378a-4435-bbf2-328bdb2ea339
def test_load_policy():
    manifest_path = MagicMock()
    manifest_path.read_text.return_value = "version: 1\nsteps:\n  - name: init\n"
    assets = SimpleNamespace(manifest_path=manifest_path)

    result = load_policy(assets)

    assert result == {"version": 1, "steps": [{"name": "init"}]}
    manifest_path.read_text.assert_called_once_with(encoding="utf-8")
