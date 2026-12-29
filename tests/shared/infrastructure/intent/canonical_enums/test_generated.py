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


from shared.infrastructure.intent.canonical_enums import reload_enums_cache


# ID: 89812253-34d9-42ba-ba47-70548200b09f
def test_reload_enums_cache():
    import shared.infrastructure.intent.canonical_enums as ce

    # Seed the cache with a sentinel value
    ce._CACHE = {"sentinel": ["A", "B"]}

    reload_enums_cache()

    assert ce._CACHE is None
