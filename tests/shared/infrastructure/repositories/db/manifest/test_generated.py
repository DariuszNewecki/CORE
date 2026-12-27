from __future__ import annotations

from shared.infrastructure.repositories.db.manifest import ManifestError


# ID: 358bae81-b40d-4ed2-8242-9d4571e7db30
def test_ManifestError():
    err = ManifestError("manifest is structurally invalid")
    assert isinstance(err, ValueError)
    assert str(err) == "manifest is structurally invalid"
