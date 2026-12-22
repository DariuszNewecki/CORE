from __future__ import annotations


# ID: 48663f36-27ac-49a6-a3da-8161311f4912
def test_tolerated():
    import datetime as dt
    from unittest.mock import MagicMock

    from shared.models.dead_code_baseline import tolerated

    today = dt.date(2024, 1, 15)

    expired_entry = MagicMock()
    expired_entry.symbol = "expired.symbol"
    expired_entry.until = dt.date(2024, 1, 14)

    active_entry = MagicMock()
    active_entry.symbol = "active.symbol"
    active_entry.until = dt.date(2024, 1, 15)

    permanent_entry = MagicMock()
    permanent_entry.symbol = "permanent.symbol"
    permanent_entry.until = None

    entries = {
        "expired.symbol": expired_entry,
        "active.symbol": active_entry,
        "permanent.symbol": permanent_entry,
    }

    result = tolerated(entries, today)

    assert result == {"active.symbol", "permanent.symbol"}


from datetime import date

from shared.models.dead_code_baseline import parse_baseline


# ID: 989f357d-aba1-4112-a642-7137fd4da374
def test_parse_baseline():
    doc = {
        "baseline": [
            {"symbol": "foo.bar", "reason": "legacy", "until": "2025-01-01"},
            {"symbol": "baz.qux", "reason": "pending"},
        ]
    }

    result = parse_baseline(doc)

    assert set(result.keys()) == {"foo.bar", "baz.qux"}
    assert result["foo.bar"].symbol == "foo.bar"
    assert result["foo.bar"].reason == "legacy"
    assert result["foo.bar"].until == date(2025, 1, 1)
    assert result["baz.qux"].symbol == "baz.qux"
    assert result["baz.qux"].reason == "pending"
    assert result["baz.qux"].until is None


import datetime as dt

from shared.models.dead_code_baseline import BaselineEntry


# ID: 8e2b8aa4-3006-42c1-b397-a3b392b785ae
def test_BaselineEntry():
    entry = BaselineEntry(
        symbol="pkg.mod.func", reason="keep for API compat", until=dt.date(2030, 1, 1)
    )

    assert entry.symbol == "pkg.mod.func"
    assert entry.reason == "keep for API compat"
    assert entry.until == dt.date(2030, 1, 1)

    # `until` may be omitted / None (indefinite tolerance).
    entry_no_date = BaselineEntry(symbol="pkg.mod.other", reason="legacy", until=None)
    assert entry_no_date.until is None
