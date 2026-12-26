from __future__ import annotations

from shared.infrastructure.intent.target_class import TargetClassBoundariesError


# ID: 4cc07374-4df3-45bb-8306-8a7dd9edcae9
def test_TargetClassBoundariesError():
    error = TargetClassBoundariesError("boundaries unavailable")
    assert isinstance(error, TargetClassBoundariesError)
    assert str(error) == "boundaries unavailable"
