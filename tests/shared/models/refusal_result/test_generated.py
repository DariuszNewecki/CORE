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


# ID: 97fd7856-3eb8-4186-ae2e-ca60cfafcb54
def test_boundary_violation():
    result = RefusalResult.boundary_violation(
        component_id="planner",
        phase="planning",
        reason="Requested path crosses .intent/ boundary",
        boundary=".intent/",
        original_request="Write to .intent/secret.yaml",
    )

    assert isinstance(result, RefusalResult)
    assert result.component_id == "planner"
    assert result.ok is False
    assert result.data == {"boundary": ".intent/"}
    assert result.phase == "planning"
    assert result.confidence == 1.0
    assert result.reason == "Requested path crosses .intent/ boundary"
    assert "cannot cross .intent/ boundary" in result.suggested_action
    assert result.refusal_type == "boundary"
    assert result.original_request == "Write to .intent/secret.yaml"


from unittest.mock import MagicMock


# ID: 28187148-469c-4838-ae14-0aa77b677ab0
def test_RefusalResult_extraction_failed():
    from shared.models.refusal_result import ComponentPhase

    phase = MagicMock(spec=ComponentPhase)

    result = RefusalResult.extraction_failed(
        component_id="comp-001",
        phase=phase,
        reason="Could not parse JSON from LLM output",
        llm_response_preview="Here is the output: {malformed",
        original_request="Generate a summary",
    )

    assert isinstance(result, RefusalResult)
    assert result.component_id == "comp-001"
    assert result.ok is False
    assert result.phase is phase
    assert result.confidence == 0.0
    assert result.reason == "Could not parse JSON from LLM output"
    assert result.refusal_type == "extraction"
    assert result.original_request == "Generate a summary"
    assert result.data["extraction_method"] == "primary"
    assert result.data["llm_response_preview"] == "Here is the output: {malformed"
    assert "malformed" in result.suggested_action


# ID: a0efc14c-83f2-4e90-939d-a6d1aad52378
def test_RefusalResult_quality_threshold():
    component_id = "comp-001"
    phase = "reasoning"
    reason = "F1 score below threshold"
    quality_metrics = {"f1": 0.42, "precision": 0.8}
    original_request = "Summarize the document"

    result = RefusalResult.quality_threshold(
        component_id=component_id,
        phase=phase,
        reason=reason,
        quality_metrics=quality_metrics,
        original_request=original_request,
    )

    assert isinstance(result, RefusalResult)
    assert result.component_id == component_id
    assert result.ok is False
    assert result.data == {"quality_metrics": quality_metrics}
    assert result.phase == phase
    assert result.confidence == 0.3
    assert result.reason == reason
    assert result.refusal_type == "quality"
    assert result.original_request == original_request
    assert "constitutional quality standards" in result.suggested_action


# ID: c548e554-32f4-46a0-a43a-5886511615d5
def test_RefusalResult_to_user_message():
    result = MagicMock(spec=RefusalResult)
    result.reason = "missing required field"
    result.suggested_action = "provide the field"
    result.refusal_type = "validation"
    result.original_request = "create user"

    message = RefusalResult.to_user_message(result)

    assert "Cannot proceed: missing required field" in message
    assert "Suggestion: provide the field" in message
    assert "Refusal type: validation" in message
    assert "Original request: create user" in message
