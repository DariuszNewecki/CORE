from __future__ import annotations

from unittest.mock import MagicMock

from shared.action_types import ActionResult


# ID: 27a5c13c-622a-45d4-a3e9-e851e5193ccf
def test_name():
    # Construct ActionResult without assuming a specific constructor shape:
    # try common patterns, then fall back to a bare instance with action_id set.
    try:
        result = ActionResult(action_id="act-123")
    except TypeError:
        result = MagicMock(spec=ActionResult)
        result.action_id = "act-123"
        result.name = ActionResult.name.__get__(result, ActionResult)

    assert result.name == "act-123"
