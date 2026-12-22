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


from unittest.mock import patch

from shared.infrastructure.repositories.db.common import resolve_migration_assets


# ID: aca49221-94a5-4a34-b15c-5231f2e63f76
def test_resolve_migration_assets(tmp_path):
    from shared.infrastructure.repositories.db.common import MigrationAssets

    manifest = tmp_path / "infra" / "migrations" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("migrations: []\n")

    with patch(
        "shared.infrastructure.repositories.db.common._bundled_root",
        return_value=tmp_path,
    ):
        assets = resolve_migration_assets()

    assert isinstance(assets, MigrationAssets)
    assert assets.root == tmp_path
    assert assets.origin == "bundled"


import pathlib

from shared.infrastructure.repositories.db.common import MigrationAssets


# ID: 39e89d4f-6bf9-4a6f-8b39-ab717ca1fafc
def test_MigrationAssets_schema_sql_path():
    root = pathlib.Path("/tmp/migrations")
    assets = MigrationAssets(root=root)

    result = assets.schema_sql_path

    assert result == pathlib.Path("/tmp/migrations") / pathlib.Path("schema.sql")


# ID: 3c50d2cc-a09c-4a60-baca-5d785df4c134
def test_MigrationAssets_manifest_path():
    assets = MigrationAssets(root=pathlib.Path("/repo"))
    result = assets.manifest_path
    assert (
        result
        == pathlib.Path("/repo")
        / pathlib.Path("infra")
        / "migrations"
        / "manifest.yaml"
    )





# ID: c50850fe-51db-4c57-a2c3-cea9365ba215
def test_MigrationAssets():
    root = pathlib.Path("/tmp/assets")
    assets = MigrationAssets(root=root)

    assert assets.root == root
    assert assets.origin == "bundled"
    assert (
        assets.manifest_path
        == root / pathlib.Path("infra") / "migrations" / "manifest.yaml"
    )
    assert assets.schema_sql_path == root / pathlib.Path("schema.sql")
