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


import ast

from body.evaluators.atomic_actions_rules import is_atomic_action_candidate


# ID: 7ffe8b53-fc01-40b6-aef9-004c9c3184c5
def test_is_atomic_action_candidate():
    # 1. Name ends with "_internal" -> True (early return)
    node_internal = ast.parse("async def fetch_data_internal():\n    pass\n").body[0]
    assert isinstance(node_internal, ast.AsyncFunctionDef)
    assert is_atomic_action_candidate(node_internal) is True

    # 2. Bare @atomic_action decorator -> True
    node_bare_decorator = ast.parse(
        "@atomic_action\nasync def do_thing():\n    pass\n"
    ).body[0]
    assert is_atomic_action_candidate(node_bare_decorator) is True

    # 3. Called @atomic_action(...) decorator -> True
    node_called_decorator = ast.parse(
        "@atomic_action(name='x')\nasync def do_other():\n    pass\n"
    ).body[0]
    assert is_atomic_action_candidate(node_called_decorator) is True

    # 4. Return type annotation is ActionResult -> True
    node_returns_action_result = ast.parse(
        "async def perform() -> ActionResult:\n    pass\n"
    ).body[0]
    assert is_atomic_action_candidate(node_returns_action_result) is True

    # 5. No matching condition -> False
    node_plain = ast.parse("async def helper(x: int) -> int:\n    return x\n").body[0]
    assert is_atomic_action_candidate(node_plain) is False

    # 6. Sync function with _internal suffix is not a valid candidate: however
    #    the function only inspects attributes, so verify a plain async def
    #    with a non-matching decorator returns False.
    node_other_decorator = ast.parse(
        "@something_else\nasync def maybe_action():\n    pass\n"
    ).body[0]
    assert is_atomic_action_candidate(node_other_decorator) is False
