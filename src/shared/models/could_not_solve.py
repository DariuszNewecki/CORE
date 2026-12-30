# src/shared/models/could_not_solve.py
"""What CORE says about a finding it tried to solve and could not (CORE-REQ-018)."""

from __future__ import annotations

import json
from typing import Any


# The reasons a finding is handed to the governor because its tries ran out.
# Other delegations (no remediator for this file type, say) were never tried.
_CAP_REASONS = frozenset({"failure_cap_delegated", "noop_cap_delegated"})


# ID: 91c4b7e2-0d5f-4a38-b6e1-7f2a83d95c04
def could_not_solve(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The tries and the last reason of a finding that reached the cap.

    Reads ``payload.delegation``; returns ``{attempts, tried, reason}``, or
    None when the finding was not handed over because its tries ran out.
    """
    delegation = payload.get("delegation")
    if not isinstance(delegation, dict) or delegation.get("reason") not in _CAP_REASONS:
        return None
    return {
        "attempts": delegation.get("attempt_count")
        or payload.get("remediation_attempt_count"),
        "tried": _tried(delegation.get("attempted_actions")),
        "reason": str(delegation.get("detail") or "not recorded"),
    }


def _tried(actions: Any) -> list[str]:
    """The names of the attempted actions, from either stored form."""
    if not actions:
        return []
    if not isinstance(actions, list):
        actions = [actions]
    return [
        str(a.get("action_id") or json.dumps(a)) if isinstance(a, dict) else str(a)
        for a in actions
    ]


# ID: c8e05a6d-3b91-47f2-8d4c-10f7b2e6a95b
def could_not_solve_text(payload: dict[str, Any]) -> str | None:
    """The same in plain text for a listing, or None."""
    outcome = could_not_solve(payload)
    if outcome is None:
        return None
    return (
        f"Could not solve ({outcome['attempts'] or 'unknown number of'} tries)\n"
        f"Tried: {', '.join(outcome['tried']) or 'not recorded'}\n"
        f"Last reason: {outcome['reason']}"
    )
