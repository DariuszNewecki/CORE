from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.intent.canonical_enums import get_enum_members


# ID: e09e4571-c2b0-4316-b262-e07d189f8559
def test_get_enum_members():
    fake_cache = {"status": frozenset({"active", "inactive"})}
    with patch(
        "shared.infrastructure.intent.canonical_enums._populate_cache",
        return_value=fake_cache,
    ):
        members = get_enum_members("status")

    assert members == frozenset({"active", "inactive"})
