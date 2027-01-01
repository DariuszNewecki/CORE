from __future__ import annotations

from body.evaluators.atomic_actions_evaluator import AtomicActionsEvaluator


# ID: ecc172bb-0b5d-4fb7-9d8f-918d3d75d11f
def test_AtomicActionsEvaluator_component_id():
    instance = object.__new__(AtomicActionsEvaluator)

    # If component_id is exposed as a property, access it via the instance;
    # otherwise call it like a regular method. The returned value must be exact.
    attr = getattr(AtomicActionsEvaluator, "component_id")
    if isinstance(attr, property):
        result = instance.component_id
    else:
        result = instance.component_id()

    assert result == "atomicactionsevaluator"
    assert isinstance(result, str)
    assert result.islower()
    assert len(result) == len("atomicactionsevaluator")
    assert result != ""
    assert result != "atomic_actions_evaluator"
