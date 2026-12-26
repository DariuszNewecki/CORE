from __future__ import annotations

from shared.infrastructure.intent.target_class import TargetClassBoundariesError


# ID: 4cc07374-4df3-45bb-8306-8a7dd9edcae9
def test_TargetClassBoundariesError():
    error = TargetClassBoundariesError("boundaries unavailable")
    assert isinstance(error, TargetClassBoundariesError)
    assert str(error) == "boundaries unavailable"


from shared.infrastructure.intent.target_class import TargetClassBoundary


# ID: 045411d1-a73f-4a74-919e-4d08257de57c
def test_TargetClassBoundary():
    boundary = TargetClassBoundary(prefix="src/domain/", target_class="DomainLayer")

    assert boundary.prefix == "src/domain/"
    assert boundary.target_class == "DomainLayer"
