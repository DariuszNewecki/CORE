from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.infrastructure.llm.fallback_client import FallbackAwareLLMClient


@pytest.mark.asyncio
# ID: c8458b92-8498-4789-a4a9-aeaae67740ca
async def test_FallbackAwareLLMClient():
    fake_client = MagicMock()
    fake_client.model_name = "test-model"
    fake_client.make_request_async = AsyncMock(return_value="hello")

    # ID: 1a1a3835-87a1-44c2-bf01-2b8ef58e82d5
    async def factory():
        return fake_client

    client = FallbackAwareLLMClient(
        client_factories=[factory],
        resource_names=["primary"],
    )

    result = await client.make_request_async("prompt", temperature=0.1)

    assert result == "hello"
    assert client.served_model == "test-model"
    fake_client.make_request_async.assert_awaited_once_with("prompt", temperature=0.1)
