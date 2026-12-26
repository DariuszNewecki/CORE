from __future__ import annotations

from shared.infrastructure.intent.external_run_seed import SeedError


# ID: 02ecf3bf-3f30-4650-aa0a-125f9472ca4a
def test_SeedError():
    error = SeedError("refused: seed document out of date")

    assert isinstance(error, Exception)
    assert "refused" in str(error)
    assert error.args == ("refused: seed document out of date",)


from shared.infrastructure.intent.external_run_seed import (
    validate_isolated_database_name,
)


# ID: d621d3b0-d671-4391-b205-7bf56a2d8033
def test_validate_isolated_database_name() -> None:
    # Happy path: a disposable-shaped database name is accepted without error.
    result = validate_isolated_database_name("core_unitd_0123456789abcdef")
    assert result is None


from pathlib import Path

from shared.infrastructure.intent.external_run_seed import SeedDocument


# ID: f6436569-abcb-48d8-b7df-bdcf01ae586e
def test_SeedDocument():
    resources = (
        {"name": "alpha", "kind": "resource"},
        {"name": "beta", "kind": "resource"},
    )
    assignments = ({"name": "a1"},)
    system_config = {"enabled": True}
    source_dir = Path("/tmp/seed")
    file_hashes = {"seed.yaml": "abc123"}

    doc = SeedDocument(
        resources=resources,
        assignments=assignments,
        system_config=system_config,
        source_dir=source_dir,
        file_hashes=file_hashes,
    )

    assert doc.resources == resources
    assert doc.assignments == assignments
    assert doc.system_config == system_config
    assert doc.source_dir == source_dir
    assert doc.file_hashes == file_hashes

    found = doc.resource("beta")
    assert found == {"name": "beta", "kind": "resource"}

    assert doc.resource("missing") is None

    default_doc = SeedDocument(
        resources=(),
        assignments=(),
        system_config={},
        source_dir=source_dir,
    )
    assert default_doc.resource("alpha") is None
    assert default_doc.file_hashes == {}


# ID: 291c79c1-f203-4afc-814a-f485ee77da53
def test_SeedDocument_resource():
    resources = [
        {"name": "alpha", "kind": "file"},
        {"name": "beta", "kind": "note"},
    ]
    seed = SeedDocument(
        resources=resources,
        assignments={},
        system_config={},
        source_dir="/tmp/src",
    )

    result = seed.resource("beta")

    assert result == {"name": "beta", "kind": "note"}
