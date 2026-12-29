# src/mind/logic/engines/ast_gate/checks/test_gen_acceptance_check.py

"""
TestGenAcceptanceCheck — drift-guard for ADR-135 D6 / ADR-140 Amendment 2026-07-14
(later), decision 8 (#791, #800).

Detects the specific drift that produced #791: the test-generation acceptance
loop silently reverting to a static-only gate (IntentGuardAcceptanceCondition
alone) after the runtime pytest gate (PytestAcceptanceCondition) is removed or
never wired into the CompositeAcceptanceCondition passed to
PromptModelIterativeAgent.generate(). The mapping names the conditions that must
be there; since #1706 also BreakProofAcceptanceCondition, which refuses a test
that notices no fault in its function.

Static-verification ceiling (named explicitly per #801): this is an AST check.
It proves that each required condition is *referenced* inside a
CompositeAcceptanceCondition([...]) construction in the scoped file — it
cannot prove evaluate() actually executes on every real invocation, or that a
rejection is honored rather than silently swallowed by some future edit that
keeps this static shape intact while defeating its intent. It catches
wholesale removal/replacement of the runtime gate (the failure mode that
actually happened), not a subtler in-place neutering of it.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path


_COMPOSITE_NAME = "CompositeAcceptanceCondition"
_PYTEST_GATE_NAME = "PytestAcceptanceCondition"
_WHY = {
    _PYTEST_GATE_NAME: (
        "ADR-135 D6's 10/10 recovery-rate evidence is conditioned on a runtime "
        "execution signal inside the acceptance loop, not a static-only gate "
        "(ADR-140 Amendment 2026-07-14, later; #791)."
    ),
    "BreakProofAcceptanceCondition": (
        "Without it a test that notices no fault in its function is accepted (#1706)."
    ),
}


# ID: 6f3e8b2a-7c1d-4e9a-b5f6-2a1c9d8e4b70
class TestGenAcceptanceCheck:
    """Detect a test-generation acceptance composite missing a required gate."""

    @classmethod
    # ID: 9d2c5a1e-3f7b-4c8a-9e6d-1b4f7a2c8e93
    def check(
        cls,
        tree: ast.AST,
        file_path: Path,
        required: Sequence[str] = (_PYTEST_GATE_NAME,),
    ) -> list[str]:
        """Return violations if the file builds an acceptance composite
        without every condition named in *required* (the mapping's
        ``required_conditions``) among its conditions.

        No violation is raised if the file constructs no composite at all —
        that is out of scope for this check (it targets drift in an existing
        wiring point, not the presence of the wiring point itself).
        """
        violations: list[str] = []
        for call in ast.walk(tree):
            if (
                not isinstance(call, ast.Call)
                or cls._call_name(call) != _COMPOSITE_NAME
            ):
                continue
            present = cls._conditions(call)
            violations += [
                f"{file_path}:{call.lineno} - {_COMPOSITE_NAME}(...) does not include "
                f"{name} among its conditions. {_WHY.get(name, '')}".rstrip()
                for name in required
                if name not in present
            ]
        return violations

    @staticmethod
    def _call_name(node: ast.Call) -> str | None:
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
        return None

    @classmethod
    def _conditions(cls, composite_call: ast.Call) -> set[str | None]:
        first = composite_call.args[0] if composite_call.args else None
        if not isinstance(first, ast.List):
            return set()
        return {cls._call_name(e) for e in first.elts if isinstance(e, ast.Call)}
