from __future__ import annotations

from pathlib import Path

from body.evaluators.atomic_actions_rules import AtomicActionViolation


# ID: bfdf8d63-ada1-423a-9ca1-af9353c16c20
def test_AtomicActionViolation():
    # Normal case: all fields supplied
    violation = AtomicActionViolation(
        file_path=Path("src/body/service.py"),
        function_name="handle_request",
        rule_id="ATOMIC_ACTION_MISSING_TX",
        message="Function performs multiple writes without transaction",
        line_number=42,
        severity="error",
        suggested_fix="Wrap writes in a single transaction",
    )
    assert violation.file_path == Path("src/body/service.py")
    assert violation.function_name == "handle_request"
    assert violation.rule_id == "ATOMIC_ACTION_MISSING_TX"
    assert violation.message == "Function performs multiple writes without transaction"
    assert violation.line_number == 42
    assert violation.severity == "error"
    assert violation.suggested_fix == "Wrap writes in a single transaction"

    # Defaults: optional fields omitted
    minimal = AtomicActionViolation(
        file_path=Path("src/body/other.py"),
        function_name="do_thing",
        rule_id="SOME_RULE",
        message="msg",
    )
    assert minimal.line_number is None
    assert minimal.severity == "error"
    assert minimal.suggested_fix is None

    # Failure case: required fields missing must raise TypeError
    try:
        AtomicActionViolation()  # type: ignore[call-arg]
    except TypeError:
        pass
    else:
        raise AssertionError("Expected TypeError when required fields are missing")

    # Failure case: missing only one required field must raise TypeError
    try:
        AtomicActionViolation(
            file_path=Path("src/body/x.py"),
            function_name="f",
            rule_id="R",
        )  # type: ignore[call-arg]
    except TypeError:
        pass
    else:
        raise AssertionError("Expected TypeError when message is missing")
