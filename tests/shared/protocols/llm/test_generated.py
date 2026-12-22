from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from shared.protocols.llm import LLMClientProtocol


@pytest.mark.asyncio
# ID: 49172a87-08d7-46c7-b227-906d4679e0f5
async def test_make_request_with_system_async():
    # ID: 0dc8759e-4f92-489f-842d-e6a09e719f81
    class FakeLLMClient(LLMClientProtocol):
        # ID: 6a1b7cee-b8f5-4c80-be2c-2265b41e0b85
        async def make_request_with_system_async(
            self,
            prompt: str,
            system_prompt: str,
            user_id: str = "core_system",
            max_tokens: int | None = None,
            response_format: dict[str, Any] | None = None,
            cognitive_role: str | None = None,
        ) -> str:
            return "mocked response"

    client = FakeLLMClient()
    client.make_request_with_system_async = AsyncMock(return_value="mocked response")

    result = await client.make_request_with_system_async(
        prompt="hello",
        system_prompt="you are helpful",
    )

    assert result == "mocked response"
    client.make_request_with_system_async.assert_awaited_once_with(
        prompt="hello",
        system_prompt="you are helpful",
    )
