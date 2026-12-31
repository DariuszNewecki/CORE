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


from unittest.mock import MagicMock, patch

from body.evaluators.atomic_actions_rules import validate_atomic_action


# ID: 325c4b2e-4ea6-416b-8e74-f093743a755c
def test_validate_atomic_action():
    file_path = Path("src/body/actions/example.py")

    # 1. Fully compliant candidate: decorator + ActionResult annotation + valid return.
    good_source = (
        "@atomic_action(action_id='a1', intent='do', impact='low', policies=[])\n"
        "async def my_action() -> ActionResult:\n"
        "    return ActionResult(data={'k': 'v'})\n"
    )
    good_node = next(
        n for n in ast.parse(good_source).body if isinstance(n, ast.AsyncFunctionDef)
    )
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=True,
        ) as mock_has_dec,
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=True,
        ) as mock_returns,
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[],
        ) as mock_metadata,
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[],
        ) as mock_returns_stmts,
    ):
        result = validate_atomic_action(file_path, good_node, good_source)

    assert result == []
    assert mock_has_dec.call_count == 2
    assert all(c.args == (good_node,) for c in mock_has_dec.call_args_list)
    mock_returns.assert_called_once_with(good_node)
    mock_metadata.assert_called_once_with(file_path, good_node, good_source)
    mock_returns_stmts.assert_called_once_with(file_path, good_node)

    # 2. Missing decorator: emits action_must_have_decorator, skips metadata check.
    bad_source = (
        "async def no_dec() -> ActionResult:\n"
        "    return ActionResult(data={'k': 'v'})\n"
    )
    bad_node = next(
        n for n in ast.parse(bad_source).body if isinstance(n, ast.AsyncFunctionDef)
    )
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=False,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[],
        ) as mock_metadata,
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[],
        ),
    ):
        result = validate_atomic_action(file_path, bad_node, bad_source)

    assert len(result) == 1
    v = result[0]
    assert isinstance(v, AtomicActionViolation)
    assert v.rule_id == "action_must_have_decorator"
    assert v.function_name == "no_dec"
    assert v.file_path == file_path
    assert v.line_number == bad_node.lineno
    assert v.severity == "error"
    assert "missing @atomic_action decorator" in v.message
    mock_metadata.assert_not_called()

    # 3. Missing ActionResult return annotation: emits action_must_return_result.
    no_annotation_source = (
        "@atomic_action(action_id='a1', intent='do', impact='low', policies=[])\n"
        "async def no_annot():\n"
        "    return ActionResult(data={'k': 'v'})\n"
    )
    no_annotation_node = next(
        n
        for n in ast.parse(no_annotation_source).body
        if isinstance(n, ast.AsyncFunctionDef)
    )
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=False,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[],
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[],
        ),
    ):
        result = validate_atomic_action(
            file_path, no_annotation_node, no_annotation_source
        )

    assert len(result) == 1
    assert result[0].rule_id == "action_must_return_result"
    assert result[0].function_name == "no_annot"
    assert result[0].severity == "error"
    assert "must return ActionResult" in result[0].message

    # 4. Both sub-checks fail plus return-statement violations are combined.
    all_bad_source = (
        "@atomic_action(action_id='a1')\n"
        "async def everything_bad():\n"
        "    return ActionResult()\n"
    )
    all_bad_node = next(
        n for n in ast.parse(all_bad_source).body if isinstance(n, ast.AsyncFunctionDef)
    )
    meta_v = MagicMock()
    meta_v.rule_id = "decorator_metadata"
    stmt_v = MagicMock()
    stmt_v.rule_id = "return_statement"
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=False,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=False,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[meta_v],
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[stmt_v],
        ),
    ):
        result = validate_atomic_action(file_path, all_bad_node, all_bad_source)

    assert [v.rule_id for v in result[:2]] == [
        "action_must_have_decorator",
        "action_must_return_result",
    ]
    assert stmt_v in result
    assert meta_v not in result
    assert len(result) == 3

    # 5. Decorator present so metadata violations ARE combined with return violations.
    both_source = (
        "@atomic_action(action_id='a1')\n"
        "async def both_bad() -> ActionResult:\n"
        "    return ActionResult()\n"
    )
    both_node = next(
        n for n in ast.parse(both_source).body if isinstance(n, ast.AsyncFunctionDef)
    )
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[meta_v],
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[stmt_v],
        ),
    ):
        result = validate_atomic_action(file_path, both_node, both_source)

    assert result == [meta_v, stmt_v]

    # 6. Empty violation sets from both sub-validators still yields a list.
    with (
        patch(
            "body.evaluators.atomic_actions_rules._has_atomic_action_decorator",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._returns_action_result",
            return_value=True,
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_decorator_metadata",
            return_value=[],
        ),
        patch(
            "body.evaluators.atomic_actions_rules._validate_return_statements",
            return_value=[],
        ),
    ):
        result = validate_atomic_action(file_path, good_node, good_source)

    assert isinstance(result, list)
    assert result == []
