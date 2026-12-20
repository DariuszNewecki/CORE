from __future__ import annotations

from datetime import date

from shared.thesis_rules import week_label


# ID: bfc27ae7-8403-43bb-bb16-4244eba6c5ee
def test_week_label():
    assert week_label(date(2026, 10, 12)) == "2026-W42"
    assert week_label(date(2026, 1, 5)) == "2026-W02"


from unittest.mock import MagicMock

from shared.thesis_rules import report_line


# ID: c81a14cb-45d7-49b8-9ae1-5d9fdc1fe7aa
def test_report_line():
    measures = MagicMock()
    measures.day = date(2025, 1, 15)
    measures.unverified_writes = 3
    measures.ai_share = 0.25
    measures.waste_per_change = 1.5
    measures.convergence = 0.8

    result = report_line(measures)

    assert result.startswith("thesis 2025-01-15:")
    assert "unverified writes 3" in result
    assert "AI authorship 25%" in result
    assert "waste 1.5 per change" in result
    assert "convergence 80%" in result
