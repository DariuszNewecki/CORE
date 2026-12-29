"""What counts as simpler (#1696)."""

from __future__ import annotations

import pytest

from body.evaluators.clarity_evaluator import ClarityEvaluator


def _function(name: str, branches: int) -> str:
    return (
        f"def {name}(x):\n" + "    if x:\n        x = 1\n" * branches + "    return x\n"
    )


BEFORE = _function("worst", 6) + _function("second", 5)


@pytest.mark.parametrize(
    ("after", "better"),
    [
        (_function("worst", 5) + _function("second", 5), True),
        # Helpers raise the total; one function got simpler.
        (_function("worst", 4) + _function("_a", 2) + _function("second", 5), True),
        (_function("worst", 6) + _function("second", 3) + _function("_a", 2), True),
        (BEFORE, False),
        (BEFORE + _function("_unused", 0), False),
        (_function("worst", 7) + _function("second", 5), False),
        # The complexity only moved to a helper.
        (_function("worst", 0) + _function("_a", 6) + _function("second", 5), False),
    ],
)
async def test_what_counts_as_simpler(after: str, better: bool) -> None:
    result = await ClarityEvaluator().execute(original_code=BEFORE, new_code=after)
    assert result.ok
    assert result.data["is_better"] is better


async def test_code_without_functions_is_no_crash() -> None:
    result = await ClarityEvaluator().execute(
        original_code="x = 1\n", new_code="x = 2\n"
    )
    assert result.ok
    assert result.data["is_better"] is False
