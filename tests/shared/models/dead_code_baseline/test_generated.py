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
