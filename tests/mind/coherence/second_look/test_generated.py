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
