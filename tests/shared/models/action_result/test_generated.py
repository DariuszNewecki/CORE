from __future__ import annotations

from datetime import UTC, datetime


# ID: f515bb2a-0524-4684-b2f8-42eaba19ef27
def test_ActionResult():
    from shared.models.action_result import ActionResult

    result = ActionResult(
        action_type="test_execution",
        ok=True,
        file_path="src/example.py",
        error_message=None,
        action_metadata={"test_count": 12, "coverage_percent": 87.5},
        agent_id="test-runner",
        duration_ms=250,
    )

    # Server default for created_at is applied by the DB; simulate it for repr
    result.created_at = datetime.now(UTC)

    assert result.action_type == "test_execution"
    assert result.ok is True
    assert result.file_path == "src/example.py"
    assert result.error_message is None
    assert result.action_metadata == {"test_count": 12, "coverage_percent": 87.5}
    assert result.agent_id == "test-runner"
    assert result.duration_ms == 250

    # Happy-path repr renders the success checkmark and action type
    repr_text = repr(result)
    assert repr_text.startswith("<ActionResult ✓ test_execution @ ")
    assert repr_text.endswith(">")

    # Failure path repr uses the cross mark
    result.ok = False
    assert "✗" in repr(result)
