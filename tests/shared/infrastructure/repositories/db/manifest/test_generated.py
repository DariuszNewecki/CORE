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
