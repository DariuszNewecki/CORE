from __future__ import annotations

from body.analyzers.target_reconnaissance_analyzer import UnavailableTopic


# ID: 34d666c4-1eae-44eb-b0ef-0e1536325f69
def test_UnavailableTopic():
    topic = UnavailableTopic(topic="tests", reason="no test framework detected")

    assert topic.topic == "tests"
    assert topic.reason == "no test framework detected"

    payload = topic.as_dict()
    assert payload == {"topic": "tests", "reason": "no test framework detected"}
    assert isinstance(payload, dict)
    assert set(payload.keys()) == {"topic", "reason"}

    # Mutating the returned dict must not affect the instance
    payload["topic"] = "mutated"
    assert topic.as_dict() == {"topic": "tests", "reason": "no test framework detected"}

    # Empty strings are preserved, not coerced
    empty = UnavailableTopic(topic="", reason="")
    assert empty.as_dict() == {"topic": "", "reason": ""}

    # Positional construction works in dataclass field order
    positional = UnavailableTopic("coverage", "tool unavailable")
    assert positional.topic == "coverage"
    assert positional.reason == "tool unavailable"
    assert positional.as_dict() == {"topic": "coverage", "reason": "tool unavailable"}
