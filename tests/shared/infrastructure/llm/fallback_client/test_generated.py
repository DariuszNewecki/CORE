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


from unittest.mock import patch

import pytest


@pytest.mark.asyncio
# ID: 61275813-fcc5-424a-a603-dde3ec04bcc2
async def test_FallbackAwareLLMClient_make_request_async():
    mock_client = AsyncMock()
    mock_client.make_request_async = AsyncMock(return_value="hello world")

    factory = MagicMock(return_value=mock_client)

    client = FallbackAwareLLMClient(
        client_factories=[factory],
        resource_names=["primary"],
    )

    with patch.object(
        client,
        "_call_with_fallback",
        new=AsyncMock(return_value="hello world"),
    ) as mock_call:
        result = await client.make_request_async("some prompt", temperature=0.5)

    assert result == "hello world"
    mock_call.assert_awaited_once_with(
        "make_request_async", "some prompt", temperature=0.5
    )


import pytest


@pytest.mark.asyncio
# ID: bb59a6ea-832d-4dc6-88fb-9a56a8a5513f
async def test_FallbackAwareLLMClient_make_request_with_system_async():
    client = MagicMock()
    client.make_request_with_system_async = AsyncMock(return_value="response")
    factory = AsyncMock(return_value=client)

    fallback_client = FallbackAwareLLMClient(
        client_factories=[factory],
        resource_names=["primary"],
    )

    result = await fallback_client.make_request_with_system_async(
        "system prompt", "user prompt"
    )

    assert result == "response"
    factory.assert_awaited_once()
    client.make_request_with_system_async.assert_awaited_once_with(
        "system prompt", "user prompt"
    )


# ID: 43904f8a-31b4-43c9-95b6-cd9326452b51
async def test_FallbackAwareLLMClient_get_embedding():
    factory = MagicMock()
    client = FallbackAwareLLMClient(
        client_factories=[factory],
        resource_names=["primary"],
    )
    client._call_with_fallback = AsyncMock(return_value=[0.1, 0.2, 0.3])

    result = await client.get_embedding("some text", model="m1")

    assert result == [0.1, 0.2, 0.3]
    client._call_with_fallback.assert_awaited_once_with(
        "get_embedding", "some text", model="m1"
    )


# ID: b36d960a-cdaa-4c68-a4f7-91277bdf258e
async def test_FallbackAwareLLMClient_get_embeddings_batch():
    expected = [[0.1, 0.2], [0.3, 0.4]]

    client = MagicMock()
    client.get_embeddings_batch = AsyncMock(return_value=expected)

    factory = AsyncMock(return_value=client)

    wrapper = FallbackAwareLLMClient(
        client_factories=[factory],
        resource_names=["default"],
    )

    result = await wrapper.get_embeddings_batch(["a", "b"])

    assert result == expected
    client.get_embeddings_batch.assert_awaited_once_with(["a", "b"])
