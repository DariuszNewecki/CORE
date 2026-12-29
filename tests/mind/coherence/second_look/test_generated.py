from __future__ import annotations

from mind.coherence.second_look import Look


# ID: fc7441a8-bb48-4054-9fec-f61483d29a76
def test_Look() -> None:
    look = Look(verdict="spurious", reason="duplicate claim", quotes=["a", "b"])

    record = look.as_record("cand-1")

    assert record == {
        "candidate_id": "cand-1",
        "verdict": "spurious",
        "reason": "duplicate claim",
        "quotes": ["a", "b"],
        "suggested_fix": "",
        "needs_decision": False,
    }


# ID: 145b0e28-aedf-4db3-9dc7-2cc85cac1ad0
def test_Look_as_record():
    look = Look(
        verdict="reject",
        reason="contradicts previous finding",
        quotes=["line 42"],
        suggested_fix="remove claim",
        needs_decision=True,
    )

    record = look.as_record("cand-123")

    assert record == {
        "candidate_id": "cand-123",
        "verdict": "reject",
        "reason": "contradicts previous finding",
        "quotes": ["line 42"],
        "suggested_fix": "remove claim",
        "needs_decision": True,
    }


from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from mind.coherence.second_look import take_second_look


# ID: fae9a4ff-0763-4666-9dab-4bb7fdf47b5d
async def test_take_second_look():
    candidate = MagicMock()
    candidate.relation = "SAMECONCERN"

    cognitive_service = AsyncMock()
    cognitive_service.ask = AsyncMock(return_value="real")

    mock_verdict = MagicMock()
    mock_verdict.verdict = "real"
    mock_verdict.reason = "found supporting text"
    mock_verdict.quotes = ["quote one"]

    with (
        patch(
            "mind.coherence.second_look._gather", return_value=["text one"]
        ) as mock_gather,
        patch(
            "mind.coherence.second_look._ask", new=AsyncMock(return_value="raw")
        ) as mock_ask,
        patch(
            "mind.coherence.second_look._settle", return_value=mock_verdict
        ) as mock_settle,
    ):
        result = await take_second_look(cognitive_service, Path("/repo"), candidate)

    mock_gather.assert_called_once_with(Path("/repo"), candidate)
    mock_ask.assert_awaited_once()
    mock_settle.assert_called_once()
    assert result.verdict == "real"
    assert result.reason == "found supporting text"
    assert result.quotes == ["quote one"]
