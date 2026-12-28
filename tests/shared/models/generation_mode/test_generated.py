from __future__ import annotations

from shared.models.generation_mode import GenerationMode


# ID: 6877b2fe-53d9-4938-b0ee-9d994f9877aa
def test_GenerationMode():
    assert GenerationMode.SINGLE_SHOT.value == "single_shot"
    assert GenerationMode.ITERATIVE.value == "iterative"

    assert GenerationMode("single_shot") is GenerationMode.SINGLE_SHOT
    assert GenerationMode("iterative") is GenerationMode.ITERATIVE

    assert isinstance(GenerationMode.SINGLE_SHOT, str)
    assert list(GenerationMode) == [
        GenerationMode.SINGLE_SHOT,
        GenerationMode.ITERATIVE,
    ]
