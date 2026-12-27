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
