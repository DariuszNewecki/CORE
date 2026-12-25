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


import asyncio
from unittest.mock import AsyncMock, patch

from shared.atomic_action import ActionImpact, atomic_action


# ID: 3c16ffaf-3815-4549-8f33-b57e86d7772a
def test_atomic_action():
    """Happy path: decorating an async function accepting **kwargs, then awaiting the wrapper."""

    # Pick a valid ActionImpact member without assuming a specific enum name.
    if hasattr(ActionImpact, "LOW"):
        impact = ActionImpact.LOW
    else:
        impact = next(iter(ActionImpact))

    @atomic_action(
        action_id="test.action",
        intent="Verify atomic action happy path",
        impact=impact,
        policies=["policy.test"],
        category="testing",
    )
    # ID: 681f19cc-06ff-4769-b799-683f3b86c26d
    async def my_action(x: int, **kwargs) -> int:
        return x + 1

    # Metadata should be attached for introspection
    assert my_action._atomic_action_metadata.action_id == "test.action"

    with patch(
        "shared.atomic_action.verify_authorization", new=AsyncMock(return_value=True)
    ) as mock_auth:
        result = asyncio.run(my_action(41, extra="ignored"))

    assert result == 42
    assert mock_auth.called


from unittest.mock import MagicMock

from shared.atomic_action import get_action_metadata


# ID: d96da4a9-57d7-4d0f-87b0-a453db0ec02f
def test_get_action_metadata():
    # ID: e6bb0775-1ab3-4a0f-93e2-73eede08b634
    def func():
        return None

    sentinel = MagicMock(name="action_metadata")
    func._atomic_action_metadata = sentinel

    result = get_action_metadata(func)

    assert result is sentinel
