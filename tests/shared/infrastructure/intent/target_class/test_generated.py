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


from unittest.mock import MagicMock

from shared.infrastructure.intent.target_class import TargetClassBoundaries


# ID: ad527192-9ad3-408d-abd2-425f7bd9a79e
def test_TargetClassBoundaries():
    boundary_a = MagicMock()
    boundary_a.TargetClassBoundary = object
    boundary_b = MagicMock()
    boundary_b.TargetClassBoundary = object

    boundaries = TargetClassBoundaries(
        boundaries=(boundary_a, boundary_b),
        default="default_class",
    )

    assert boundaries.boundaries == (boundary_a, boundary_b)
    assert boundaries.default == "default_class"
    assert len(boundaries.boundaries) == 2
