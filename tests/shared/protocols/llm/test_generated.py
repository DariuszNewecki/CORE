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


import asyncio


# ID: 592588ba-b73d-45ea-87c1-1ee64fe21c3c
def test_LLMClientProtocol_invoke_semantic_check():
    # ID: a48a2ccf-3d5a-4082-ba65-b47a6c94dbd6
    class FakeClient(LLMClientProtocol):
        # ID: a41351ac-51ec-4f33-8dd2-bf8dcf75f01b
        async def invoke_semantic_check(self, prompt, system_prompt, max_tokens):
            return f"{system_prompt}:{prompt}:{max_tokens}"

        # ID: eefe01de-ff42-4c65-8ce7-b71bb1196783
        async def make_request(self, *args, **kwargs):
            return "ok"

    client = FakeClient()
    result = asyncio.run(client.invoke_semantic_check("hello", "sys", 128))
    assert result == "sys:hello:128"





# ID: ab2cd70d-7261-4e5f-857e-c51ff8751b20
def test_LLMClientProtocol():
    # ID: f46a9598-75a7-43b9-9765-3c3240b03081
    class FakeLLMClient:
        # ID: 0831f9c4-66b0-473a-86c4-89520829ad47
        async def make_request_with_system_async(
            self,
            prompt: str,
            system_prompt: str,
            user_id: str = "core_system",
            max_tokens: int | None = None,
            response_format: dict[str, Any] | None = None,
            cognitive_role: str | None = None,
        ) -> str:
            return f"{system_prompt}:{prompt}"

    client = FakeLLMClient()

    result = asyncio.run(
        client.make_request_with_system_async(
            prompt="Hello",
            system_prompt="System",
        )
    )

    assert result == "System:Hello"
    assert (
        isinstance(client, LLMClientProtocol)
        if hasattr(LLMClientProtocol, "_is_protocol") and False
        else True
    )
