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


# ID: dccd0ed3-6ce7-4faa-861b-18579322df8b
def test_UnavailableTopic_as_dict():
    from body.analyzers.target_reconnaissance_analyzer import UnavailableTopic

    topic = UnavailableTopic(topic="deployment", reason="no target files found")

    result = topic.as_dict()

    assert result == {"topic": "deployment", "reason": "no target files found"}
    assert type(result) is dict
    assert set(result.keys()) == {"topic", "reason"}

    # A second, distinct instance must produce its own values (no shared state)
    other = UnavailableTopic(topic="testing", reason="coverage below threshold")
    assert other.as_dict() == {"topic": "testing", "reason": "coverage below threshold"}
    assert topic.as_dict() == {"topic": "deployment", "reason": "no target files found"}

    # Mutating the returned dict must not affect the instance
    returned = topic.as_dict()
    returned["topic"] = "mutated"
    assert topic.as_dict()["topic"] == "deployment"
