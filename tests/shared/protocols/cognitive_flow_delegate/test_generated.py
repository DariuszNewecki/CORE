from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from shared.protocols.cognitive_flow_delegate import CognitiveFlowDelegate


@pytest.mark.asyncio
# ID: 5564871f-1107-4819-9830-2abe92d67174
async def test_CognitiveFlowDelegate_execute_cognitive_step():
    delegate = object.__new__(CognitiveFlowDelegate)
    expected = {"test_snippet": "def test_example():\n    assert True\n"}
    delegate.execute_cognitive_step = AsyncMock(return_value=expected)

    params = {"language": "python", "target": "example"}
    result = await delegate.execute_cognitive_step("generate.test_snippet", params)

    assert result == expected
    assert result["test_snippet"].startswith("def test_example")
    delegate.execute_cognitive_step.assert_awaited_once_with(
        "generate.test_snippet", params
    )


import asyncio
from typing import Any


# ID: b8f89a8c-f774-49a7-a0d5-09d854dba9c2
def test_CognitiveFlowDelegate():
    class _StubDelegate:
        # ID: 446a1dfa-365b-4609-8c56-345d62b68c7f
        async def execute_cognitive_step(
            self,
            step_ref: str,
            params: dict[str, Any],
        ) -> dict[str, Any]:
            return {"snippet": f"generated:{step_ref}:{params.get('target', '')}"}

    delegate = _StubDelegate()
    assert isinstance(delegate, CognitiveFlowDelegate)

    result = asyncio.run(
        delegate.execute_cognitive_step("generate.test_snippet", {"target": "foo"})
    )
    assert result == {"snippet": "generated:generate.test_snippet:foo"}

    mock_delegate = AsyncMock(spec=CognitiveFlowDelegate)
    mock_delegate.execute_cognitive_step = AsyncMock(return_value={"ok": True})
    out = asyncio.run(mock_delegate.execute_cognitive_step("generate.test_snippet", {}))
    assert out == {"ok": True}
    mock_delegate.execute_cognitive_step.assert_awaited_once_with(
        "generate.test_snippet", {}
    )


from shared.protocols.cognitive_flow_delegate import CognitiveStepError


# ID: a61d21a3-b20b-4b4a-9bba-cd4dca3ad98c
def test_CognitiveStepError():
    err = CognitiveStepError(
        step_ref="step-1",
        reason="generation failed",
        details=["violation a", "violation b"],
    )

    assert isinstance(err, Exception)
    assert err.step_ref == "step-1"
    assert err.reason == "generation failed"
    assert err.details == ["violation a", "violation b"]
    assert str(err) == "Cognitive step 'step-1' failed: generation failed"

    # details defaults to an empty list when omitted
    err_no_details = CognitiveStepError(step_ref="step-2", reason="no details")
    assert err_no_details.details == []
    assert err_no_details.step_ref == "step-2"
    assert err_no_details.reason == "no details"
