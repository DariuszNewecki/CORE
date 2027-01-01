from __future__ import annotations

import asyncio
from abc import ABC
from typing import Any
from unittest.mock import MagicMock

import pytest

from body.evaluators.base_evaluator import BaseEvaluator
from shared.component_primitive import ComponentPhase, ComponentResult


# ID: 59490d92-01df-4134-8e07-4e621b698c03
def test_BaseEvaluator() -> None:
    # BaseEvaluator is an ABC and cannot be instantiated directly
    assert issubclass(BaseEvaluator, ABC)
    with pytest.raises(TypeError):
        BaseEvaluator()  # type: ignore[abstract]

    # Concrete subclass missing execute must still be abstract
    # ID: aae9cd3c-5158-422e-9e97-07e946e01a7c
    class IncompleteEvaluator(BaseEvaluator):
        @property
        # ID: 84fdd94b-dda3-4bb6-aaed-b3e31ffa9f1f
        def component_id(self) -> str:
            return "incomplete"

    with pytest.raises(TypeError):
        IncompleteEvaluator()  # type: ignore[abstract]

    # ID: dc39cfa9-c0e5-41ad-b705-8934554bf6dc
    class DummyEvaluator(BaseEvaluator):
        @property
        # ID: 83331351-8888-4902-9320-a0af1852eb85
        def component_id(self) -> str:
            return "dummy-evaluator"

        # ID: 4401e41d-0085-4587-8870-b00226fa4632
        async def execute(self, *args: Any, **kwargs: Any) -> ComponentResult:
            return await self._create_result(
                ok=True,
                data={"metadata": {"k": "v"}, "payload": 1},
                confidence=0.75,
                duration=1.5,
                rationale="because",
            )

    # Constructor stores context (default None and explicit context)
    evaluator = DummyEvaluator()
    assert evaluator.context is None
    ctx = MagicMock()
    evaluator_ctx = DummyEvaluator(context=ctx)
    assert evaluator_ctx.context is ctx

    # component_id property
    assert evaluator.component_id == "dummy-evaluator"

    # phase property always returns ComponentPhase.AUDIT
    assert evaluator.phase is ComponentPhase.AUDIT

    # _create_result: rationale embedded in metadata, existing metadata preserved.
    # Note: data's nested metadata dict is the same object mutated by _create_result,
    # so data["metadata"] also gains the rationale key.
    res = asyncio.run(evaluator.execute())
    assert isinstance(res, ComponentResult)
    assert res.component_id == "dummy-evaluator"
    assert res.ok is True
    assert res.phase is ComponentPhase.AUDIT
    assert res.confidence == 0.75
    assert res.duration_sec == 1.5
    assert res.data["payload"] == 1
    assert res.data["metadata"] == {"k": "v", "rationale": "because"}
    assert res.metadata == {"k": "v", "rationale": "because"}

    # _create_result without rationale: must NOT inject "rationale" key
    res_no_rationale = asyncio.run(
        evaluator._create_result(
            ok=False,
            data={"metadata": {"x": 1}},
            confidence=0.0,
            duration=0.0,
        )
    )
    assert res_no_rationale.ok is False
    assert res_no_rationale.confidence == 0.0
    assert res_no_rationale.duration_sec == 0.0
    assert "rationale" not in res_no_rationale.metadata
    assert res_no_rationale.metadata == {"x": 1}
    assert res_no_rationale.phase is ComponentPhase.AUDIT
    assert res_no_rationale.component_id == "dummy-evaluator"

    # _create_result with empty-string rationale: falsy, must not be added
    res_empty_rationale = asyncio.run(
        evaluator._create_result(
            ok=True,
            data={},
            confidence=0.5,
            duration=2.0,
            rationale="",
        )
    )
    assert "rationale" not in res_empty_rationale.metadata
    assert res_empty_rationale.metadata == {}
    assert res_empty_rationale.phase is ComponentPhase.AUDIT
    assert res_empty_rationale.component_id == "dummy-evaluator"


# ID: 8fd26c10-3d83-48d9-8225-2505c3da9753
def test_component_id():
    # BaseEvaluator is abstract; provide a concrete subclass implementing
    # component_id and execute so it can be instantiated.
    class _ConcreteEvaluator(BaseEvaluator):
        @property
        # ID: 2a93b3b1-6335-4413-a62a-c7f20e520797
        def component_id(self) -> str:
            return "concrete-evaluator"

        # ID: 7579d4b5-5455-4f91-b216-13b4a32b8517
        def execute(self, *args, **kwargs):  # pragma: no cover - minimal stub
            return None

    evaluator = _ConcreteEvaluator()

    # Normal case: component_id is a class-level identifier, independent of context.
    ident = evaluator.component_id
    assert isinstance(ident, str)
    assert ident == "concrete-evaluator"

    # Stable across instances and unaffected by context construction.
    other = _ConcreteEvaluator()
    other.context = object()
    assert other.component_id == ident
    assert other.component_id == evaluator.component_id

    # Accessing twice yields the same value (no per-call randomness / mutation).
    assert evaluator.component_id == evaluator.component_id

    # Direct instantiation of the abstract base must fail.
    try:
        BaseEvaluator()  # type: ignore[abstract]
        raise AssertionError("BaseEvaluator should not be instantiable")
    except TypeError:
        pass
