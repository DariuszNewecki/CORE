from __future__ import annotations

from shared.infrastructure.repositories.db.manifest import ManifestError


# ID: 358bae81-b40d-4ed2-8242-9d4571e7db30
def test_ManifestError():
    err = ManifestError("manifest is structurally invalid")
    assert isinstance(err, ValueError)
    assert str(err) == "manifest is structurally invalid"


from shared.infrastructure.repositories.db.manifest import MigrationEntry


# ID: ef5bb0fe-a53b-4bc7-ae49-fb8a605bf64e
def test_MigrationEntry():
    entry = MigrationEntry(id="20240101_add_users")

    assert entry.id == "20240101_add_users"
    assert entry.verify is None
    assert entry.reconcilable is False
    assert entry.transactional is True

    custom = MigrationEntry(
        id="20240102_add_roles",
        verify="SELECT 1",
        reconcilable=True,
        transactional=False,
    )

    assert custom.id == "20240102_add_roles"
    assert custom.verify == "SELECT 1"
    assert custom.reconcilable is True
    assert custom.transactional is False


from shared.infrastructure.repositories.db.manifest import Baseline


# ID: 8d9c0ca8-5922-45c2-88cb-88ea1dde8876
def test_Baseline():
    baseline = Baseline(
        tag="v1.2.0",
        through="0010_add_index",
        probes=("0001_init", "0005_seed"),
    )

    assert baseline.tag == "v1.2.0"
    assert baseline.through == "0010_add_index"
    assert baseline.probes == ("0001_init", "0005_seed")
    assert isinstance(baseline.probes, tuple)


from pathlib import Path
from unittest.mock import MagicMock

from shared.infrastructure.repositories.db.manifest import Manifest


# ID: 33a7b8ba-42ba-4f6d-a144-5930147551ce
def test_Manifest():
    entry1 = MagicMock()
    entry1.id = "001_init"
    entry2 = MagicMock()
    entry2.id = "002_users"
    entry3 = MagicMock()
    entry3.id = "003_orders"

    baseline = MagicMock()
    baseline.tag = "v1.0"

    manifest = Manifest(
        directory=Path("migrations"),
        entries=(entry1, entry2, entry3),
        baselines=(baseline,),
    )

    assert manifest.order == ("001_init", "002_users", "003_orders")

    assert manifest.entry("002_users") is entry2
    assert manifest.baseline("v1.0") is baseline

    through = manifest.entries_through("002_users")
    assert through == (entry1, entry2)

    repo_root = Path("/repo")
    assert manifest.sql_path("001_init", repo_root) == Path("/repo/migrations/001_init")


# ID: ee6f5866-0ed0-4a66-aeef-9e497d77bbec
def test_Manifest_order():
    e1 = MagicMock()
    e1.id = "entry-1"
    e2 = MagicMock()
    e2.id = "entry-2"

    manifest = Manifest.__new__(Manifest)
    object.__setattr__(manifest, "entries", [e1, e2])

    result = manifest.order

    assert result == ("entry-1", "entry-2")


# ID: ea9419e6-28af-4045-a580-ed1160701769
def test_Manifest_entry():
    manifest = MagicMock()
    entry_one = MagicMock()
    entry_one.id = "mig_001"
    entry_two = MagicMock()
    entry_two.id = "mig_002"
    manifest.entries = [entry_one, entry_two]

    result = Manifest.entry(manifest, "mig_002")

    assert result is entry_two


from types import SimpleNamespace


# ID: 6ba2b30d-63a0-471b-b152-21a7cc8b45a9
def test_Manifest_baseline():
    class _FakeManifest(Manifest):
        def __init__(self, baselines):
            object.__setattr__(self, "baselines", baselines)

    target = SimpleNamespace(tag="v1.0.0")
    other = SimpleNamespace(tag="v2.0.0")
    manifest = _FakeManifest([other, target])

    result = Manifest.baseline(manifest, "v1.0.0")

    assert result is target
    assert result.tag == "v1.0.0"


# ID: afc95b9c-004d-48d7-a21b-48e22a573850
def test_Manifest_sql_path():
    manifest = MagicMock(spec=Manifest)
    manifest.directory = Path("migrations")

    repo_root = Path("/tmp/repo")
    mig_id = "0001_init.sql"

    result = Manifest.sql_path(manifest, mig_id, repo_root)

    assert result == repo_root / Path("migrations") / mig_id
    assert result == Path("/tmp/repo/migrations/0001_init.sql")


from shared.infrastructure.repositories.db.manifest import parse_manifest


# ID: b5685cbe-7a0e-47f2-bc3d-68528650092e
def test_parse_manifest():
    policy = {
        "migrations": {
            "directory": "db/migrations",
            "order": ["001_init.sql", "002_add_table.sql"],
            "probes": {
                "001_init.sql": {
                    "verify": "SELECT 1",
                    "reconcilable": False,
                    "transactional": True,
                }
            },
            "baselines": {
                "v1": {"through": "001_init.sql", "probes": ["SELECT 1"]},
                "v2": {"through": "002_add_table.sql", "probes": ["SELECT 2"]},
            },
        }
    }

    manifest = parse_manifest(policy)

    assert manifest.directory == Path("db/migrations")
    assert len(manifest.entries) == 2
    assert manifest.entries[0].id == "001_init.sql"
    assert manifest.entries[0].verify == "SELECT 1"
    assert manifest.entries[0].reconcilable is False
    assert manifest.entries[0].transactional is True
    assert manifest.entries[1].id == "002_add_table.sql"
    assert manifest.entries[1].verify is None
    assert len(manifest.baselines) == 2
    assert manifest.baselines[0].tag == "v1"
    assert manifest.baselines[0].through == "001_init.sql"
    assert manifest.baselines[0].probes == ("SELECT 1",)
    assert manifest.baselines[1].tag == "v2"
    assert manifest.baselines[1].through == "002_add_table.sql"
    assert manifest.baselines[1].probes == ("SELECT 2",)


import pytest

from shared.infrastructure.repositories.db.manifest import (
    verify_manifest_matches_disk,
)


# ID: 4ec5a464-66a2-410b-b3f4-2c56f07a1640
def test_verify_manifest_matches_disk(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_init.sql").write_text("CREATE TABLE t (id INT);")
    (migrations / "0002_add_col.sql").write_text("ALTER TABLE t ADD COLUMN c INT;")

    manifest = MagicMock()
    manifest.directory = "migrations"
    manifest.order = ["0001_init.sql", "0002_add_col.sql"]

    # Happy path: manifest and disk agree, so no error is raised.
    verify_manifest_matches_disk(manifest, tmp_path)

    # Sanity: the function must reject a mismatch.
    (migrations / "0003_unledgered.sql").write_text("CREATE TABLE u (id INT);")
    with pytest.raises(ManifestError):
        verify_manifest_matches_disk(manifest, tmp_path)


from unittest.mock import patch

from shared.infrastructure.repositories.db.manifest import load_manifest


# ID: 809aad1e-67dd-41cc-b280-71275c66493c
def test_load_manifest():
    fake_assets = MagicMock()
    fake_assets.root = "/fake/root"
    fake_manifest = MagicMock()

    with (
        patch(
            "shared.infrastructure.repositories.db.manifest.resolve_migration_assets",
            return_value=fake_assets,
        ) as mock_resolve,
        patch(
            "shared.infrastructure.repositories.db.manifest.load_policy",
            return_value="policy-yaml",
        ) as mock_load_policy,
        patch(
            "shared.infrastructure.repositories.db.manifest.parse_manifest",
            return_value=fake_manifest,
        ) as mock_parse,
        patch(
            "shared.infrastructure.repositories.db.manifest.verify_manifest_matches_disk"
        ) as mock_verify,
    ):
        result = load_manifest()

    assert result is fake_manifest
    mock_resolve.assert_called_once_with()
    mock_load_policy.assert_called_once_with(fake_assets)
    mock_parse.assert_called_once_with("policy-yaml")
    mock_verify.assert_called_once_with(fake_manifest, fake_assets.root)
