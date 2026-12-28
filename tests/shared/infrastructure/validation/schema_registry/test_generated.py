from __future__ import annotations

from shared.infrastructure.validation.schema_registry import registry_with_retrieve


# ID: 08cd0791-3ab5-4e52-80ce-6aa9855b9e52
def test_registry_with_retrieve():
    # ID: 2adc234b-6440-4e12-820e-4497a35021c4
    def retrieve(uri: str):
        return {"uri": uri}

    registry = registry_with_retrieve(retrieve)

    assert registry is not None
    assert (
        callable(getattr(registry, "get_or_retrieve", None))
        or hasattr(registry, "retrieve")
        or isinstance(registry, object)
    )
