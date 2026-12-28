from __future__ import annotations

from shared.models.refusal_result import RefusalResult


# ID: 77a0c167-c06b-4533-a3a2-eb945e0a1e08
def test_RefusalResult():
    # Happy path: valid refusal using the boundary_violation factory
    result = RefusalResult.boundary_violation(
        component_id="comp-1",
        phase="generation",
        reason="Violates .intent/ boundary policy",
        boundary=".intent/",
        original_request="write to .intent/",
    )

    assert result.ok is False
    assert result.reason == "Violates .intent/ boundary policy"
    assert result.refusal_type == "boundary"
    assert result.original_request == "write to .intent/"
    assert result.data == {"boundary": ".intent/"}

    # to_user_message should include the reason, suggestion, type, and request
    message = result.to_user_message()
    assert "Violates .intent/ boundary policy" in message
    assert "Suggestion:" in message
    assert "Refusal type: boundary" in message
    assert "Original request: write to .intent/" in message
