from __future__ import annotations

from shared.atomic_action import ActionMetadata


# ID: 0a208585-160f-486e-bd4f-0eb521975d32
def test_ActionMetadata():
    ActionMetadata.__annotations__["impact"]
    impact = object()

    metadata = ActionMetadata(
        action_id="act-123",
        intent="perform atomic update",
        impact=impact,
        policies=["policy-a", "policy-b"],
        category="mutation",
    )

    assert metadata.action_id == "act-123"
    assert metadata.intent == "perform atomic update"
    assert metadata.impact is impact
    assert metadata.policies == ["policy-a", "policy-b"]
    assert metadata.category == "mutation"
