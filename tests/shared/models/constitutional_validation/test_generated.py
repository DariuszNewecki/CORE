from __future__ import annotations

from shared.models.constitutional_validation import ViolationLike


# ID: db4f8011-9e1e-4e49-be0d-479c5438ebd7
def test_ViolationLike():
    # ID: b58e573e-172f-4e6c-8a0f-d6d2e6f7eae9
    class FakeViolation:
        severity = "error"
        rule_name = "test_rule"
        message = "something went wrong"
        path = "src/example.py"

    violation: ViolationLike = FakeViolation()

    assert violation.severity == "error"
    assert violation.rule_name == "test_rule"
    assert violation.message == "something went wrong"
    assert violation.path == "src/example.py"

    for attr in ("severity", "rule_name", "message", "path"):
        assert hasattr(violation, attr)
        assert isinstance(getattr(violation, attr), str)
