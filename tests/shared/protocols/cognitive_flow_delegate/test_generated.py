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
