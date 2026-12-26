from __future__ import annotations

from shared.infrastructure.intent.law_state import LawState


# ID: ff0559e3-0c94-42a4-8fc5-a4aca5c2e77b
def test_LawState():
    state = LawState(relationship="MATCH", head_sha="abc123")

    assert state.relationship == "MATCH"
    assert state.head_sha == "abc123"
    assert state.record_digest is None
    assert state.evaluated_digest is None
    assert state.drift_paths == []
    assert state.reason is None


import hashlib

from shared.infrastructure.intent.law_state import law_digest


# ID: 1b5fbf4e-7550-4d6c-bb61-c0e29eadb939
def test_law_digest():
    blobs = {"b.py": "blob2", "a.py": "blob1"}
    result = law_digest(blobs)

    expected_payload = "a.py\0blob1\nb.py\0blob2\n"
    expected = hashlib.sha256(expected_payload.encode("utf-8")).hexdigest()

    assert result == expected
    # Order-independent: equal maps give equal digests.
    assert law_digest({"a.py": "blob1", "b.py": "blob2"}) == result
