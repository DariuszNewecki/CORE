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


from shared.thesis_rules import breaches


# ID: b5fd4399-180e-44a4-bf06-960ae5e820fd
def test_breaches():
    today = MagicMock()
    today.day = date(2026, 11, 15)
    today.unverified_writes = 0
    today.ai_share = 0.95
    today.waste_per_change = 1.0
    today.convergence = 1.0

    past = MagicMock()
    past.day = date(2026, 10, 15)
    past.unverified_writes = 0
    past.ai_share = 0.95
    past.waste_per_change = 1.5
    past.convergence = 1.0

    result = breaches(today, [past])
    assert result == []


from shared.thesis_rules import stored_unverified


# ID: bc53cf10-3f3c-4dc5-ba10-d058f5524d9e
def test_stored_unverified():
    records = [
        {
            "unverified_breaches": [
                {"sha": "aaa", "first_seen": "2026-10-15"},
                {"sha": "bbb", "first_seen": "2026-10-13"},
            ],
        },
        {
            "unverified_breaches": [
                {"sha": "aaa", "first_seen": "2026-10-14"},
                {"sha": "ccc", "first_seen": "2026-10-16"},
                {"sha": "old", "first_seen": "2026-10-01"},
            ],
            "unverified_corrections": [
                {"sha": "ccc"},
            ],
        },
    ]

    result = stored_unverified(records)

    assert result == [
        {"sha": "bbb", "first_seen": "2026-10-13"},
        {"sha": "aaa", "first_seen": "2026-10-14"},
    ]


from shared.thesis_rules import Breach


# ID: 5a0c8ae0-bff2-4039-8c25-2cee7d91dcc0
def test_Breach():
    breach = Breach(measure="sharpe_ratio", message="Sharpe dropped below threshold")
    assert breach.measure == "sharpe_ratio"
    assert breach.message == "Sharpe dropped below threshold"


from shared.thesis_rules import ThesisMeasures


# ID: ad84c885-7486-46e4-9be2-1ecf9b3fc004
def test_ThesisMeasures_from_payload():
    payload = {
        "day": "2024-06-15",
        "unverified_writes": 3,
        "ai_share": 0.42,
        "waste_per_change": 1.5,
        "convergence": 0.87,
    }

    result = ThesisMeasures.from_payload(payload)

    assert isinstance(result, ThesisMeasures)
    assert result.day == date(2024, 6, 15)
    assert result.unverified_writes == 3
    assert result.ai_share == 0.42
    assert result.waste_per_change == 1.5
    assert result.convergence == 0.87


from shared.thesis_rules import MEASURES


# ID: 59feebe7-4fd9-4c0d-9abb-b34fdfde32c7
def test_ThesisMeasures_as_payload():
    fm = ThesisMeasures(
        day=date(2024, 1, 15),
        unverified_writes=3,
        ai_share=0.25,
        waste_per_change=1.5,
        convergence=0.75,
    )

    payload = fm.as_payload()

    assert payload == {
        "day": "2024-01-15",
        "unverified_writes": 3,
        "ai_share": 0.25,
        "waste_per_change": 1.5,
        "convergence": 0.75,
    }
    assert set(payload.keys()) == {"day", *MEASURES}





# ID: 832e8428-b93c-459e-b2c2-e451c8f10e21
def test_ThesisMeasures():
    day = date(2024, 5, 1)
    measures = ThesisMeasures(
        day=day,
        unverified_writes=7,
        ai_share=0.42,
        waste_per_change=1.25,
        convergence=0.9,
    )

    payload = measures.as_payload()

    assert payload == {
        "day": "2024-05-01",
        "unverified_writes": 7,
        "ai_share": 0.42,
        "waste_per_change": 1.25,
        "convergence": 0.9,
    }

    restored = ThesisMeasures.from_payload(payload)

    assert restored.day == day
    assert restored.unverified_writes == 7
    assert restored.ai_share == 0.42
    assert restored.waste_per_change == 1.25
    assert restored.convergence == 0.9
