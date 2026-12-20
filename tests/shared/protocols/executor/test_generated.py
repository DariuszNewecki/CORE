from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from shared.protocols.executor import ActionExecutorProtocol


@pytest.mark.asyncio
# ID: 1b774aa2-a84d-43cd-8cc7-6e9bcbb9234a
async def test_ActionExecutorProtocol_execute():
    expected_result = AsyncMock()

    executor = AsyncMock(spec=ActionExecutorProtocol)
    executor.execute = AsyncMock(return_value=expected_result)

    result = await executor.execute("fix.format", write=False, path="src/file.py")

    executor.execute.assert_awaited_once_with(
        "fix.format", write=False, path="src/file.py"
    )
    assert result is expected_result
