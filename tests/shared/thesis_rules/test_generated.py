from __future__ import annotations

from datetime import date

from shared.thesis_rules import week_label


# ID: bfc27ae7-8403-43bb-bb16-4244eba6c5ee
def test_week_label():
    assert week_label(date(2026, 10, 12)) == "2026-W42"
    assert week_label(date(2026, 1, 5)) == "2026-W02"
