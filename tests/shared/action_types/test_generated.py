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


from unittest.mock import patch


# ID: d8ca5825-7b78-41af-b634-0d1ae4fc50dc
def test_ActionResult():
    mock_config = MagicMock()
    mock_config.action.max_data_size_bytes = 1024 * 1024

    with patch(
        "shared.infrastructure.intent.operational_config.load_operational_config",
        return_value=mock_config,
    ):
        result = ActionResult(
            action_id="fix.ids",
            ok=True,
            data={"items_fixed": 3, "items_failed": 0},
            duration_sec=0.42,
            logs=["started", "done"],
            warnings=["fallback used"],
            suggestions=["run check.imports"],
        )

    assert result.action_id == "fix.ids"
    assert result.ok is True
    assert result.data == {"items_fixed": 3, "items_failed": 0}
    assert result.duration_sec == 0.42
    assert result.impact is None
    assert result.logs == ["started", "done"]
    assert result.warnings == ["fallback used"]
    assert result.suggestions == ["run check.imports"]
    assert result.name == "fix.ids"


# ID: 91add031-9955-4bdb-8364-61a1b9379af3
def test_ActionImpact():
    from shared.action_types import ActionImpact

    # Enum has the four expected members with correct values
    assert ActionImpact.READ_ONLY.value == "read-only"
    assert ActionImpact.WRITE_METADATA.value == "write-metadata"
    assert ActionImpact.WRITE_CODE.value == "write-code"
    assert ActionImpact.WRITE_DATA.value == "write-data"

    # Members are distinct instances
    assert ActionImpact.READ_ONLY is not ActionImpact.WRITE_DATA
    assert len(ActionImpact) == 4

    # Lookup by value works
    assert ActionImpact("read-only") is ActionImpact.READ_ONLY
    assert ActionImpact("write-data") is ActionImpact.WRITE_DATA
