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
