from __future__ import annotations

from unittest.mock import patch

from mind.logic.engines.workflow_gate.mypy_env import environment_gaps


# ID: 1e6a915f-10a8-4211-9a2e-2943d2524d57
def test_environment_gaps():
    output = (
        'foo.py:1: error: Cannot find implementation or library stub for module named "requests"  [import]\n'
        'bar.py:2: error: Cannot find implementation or library stub for module named "unknown_mod"  [import]\n'
        'baz.py:3: error: Library stubs not installed for "yaml"  [import]\n'
        'qux.py:4: error: Cannot find implementation or library stub for module named "requests"  [import]\n'
    )

    with (
        patch(
            "mind.logic.engines.workflow_gate.mypy_env._declared_distributions",
            return_value={"requests", "pyyaml", "yaml"},
        ),
        patch(
            "mind.logic.engines.workflow_gate.mypy_env._is_declared",
            side_effect=lambda mod, declared: mod in declared,
        ),
    ):
        result = environment_gaps(output, "/repo")

    assert result == ["requests", "yaml"]
