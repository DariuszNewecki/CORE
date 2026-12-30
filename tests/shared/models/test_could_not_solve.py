# tests/shared/models/test_could_not_solve.py
"""A finding whose tries ran out says so, with the tries and the reason."""

from __future__ import annotations

import pytest

from shared.models.could_not_solve import could_not_solve, could_not_solve_text


@pytest.mark.parametrize(
    ("actions", "tried"),
    [
        ("llm_remediation_ceremony", ["llm_remediation_ceremony"]),
        (
            [{"action_id": "fix.format", "order": 0}, {"action_id": "fix.lint"}],
            ["fix.format", "fix.lint"],
        ),
        (None, []),
    ],
)
def test_reads_every_stored_form(actions, tried) -> None:
    payload = {
        "remediation_attempt_count": 3,
        "delegation": {
            "reason": "failure_cap_delegated",
            "detail": "tests failed",
            "attempted_actions": actions,
        },
    }
    assert could_not_solve(payload) == {
        "attempts": 3,
        "tried": tried,
        "reason": "tests failed",
    }


def test_text_names_the_tries_and_the_reason() -> None:
    text = could_not_solve_text(
        {
            "delegation": {
                "reason": "noop_cap_delegated",
                "detail": "the change did nothing",
                "attempt_count": 3,
            }
        }
    )
    assert text == (
        "Could not solve (3 tries)\n"
        "Tried: not recorded\n"
        "Last reason: the change did nothing"
    )


@pytest.mark.parametrize(
    "payload", [{}, {"delegation": {"reason": "no_autonomous_remediator"}}]
)
def test_a_finding_that_was_never_tried_does_not_claim_it(payload) -> None:
    assert could_not_solve(payload) is None
    assert could_not_solve_text(payload) is None
