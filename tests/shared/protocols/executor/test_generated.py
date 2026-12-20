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



import pytest


# ID: a3b70157-8c1b-44c2-a280-017864e03c9f
def test_ActionExecutorProtocol():
    # Protocol classes are expected to be runtime-checkable structural interfaces
    # (or at minimum define the execute attribute). Verify the structural contract:
    # ID: b0b7e5e0-022d-4a58-8c06-b556cf9c4ca6
    class FakeExecutor:
        # ID: f5ed5827-bb9d-4e3e-9044-48f95898e2de
        async def execute(self, action_id: str, write: bool = False, **params):
            return {"action_id": action_id, "write": write, "params": params}

    executor = FakeExecutor()

    # Structural conformance: the fake implements the required 'execute' method
    assert hasattr(executor, "execute")
    assert callable(executor.execute)

    # If the Protocol is runtime_checkable, isinstance should succeed structurally
    if getattr(ActionExecutorProtocol, "_is_runtime_protocol", False):
        assert isinstance(executor, ActionExecutorProtocol)

    # Happy path: executing via the fake returns a result
    import asyncio

    result = asyncio.run(executor.execute("fix.format", write=False, path="a.py"))
    assert result["action_id"] == "fix.format"
    assert result["write"] is False
    assert result["params"] == {"path": "a.py"}
