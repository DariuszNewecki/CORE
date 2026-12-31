from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.llm.client import LLMClient


@pytest.mark.asyncio
# ID: e7a6d2fa-cd74-4d8f-a1b2-94408daadc9e
async def test_LLMClient():
    provider = MagicMock()
    provider.model_name = "test-model"
    provider.context_window = AsyncMock(return_value=None)
    provider.chat_completion = AsyncMock(return_value="hello response")

    resource_config = MagicMock()
    resource_config.resource_name = "test-resource"
    resource_config.get_rate_limit = AsyncMock(return_value=0)
    resource_config.get_max_concurrent = AsyncMock(return_value=5)

    client = LLMClient(provider, resource_config)
    client._semaphore = asyncio.Semaphore(5)

    MagicMock(side_effect=provider.chat_completion)

    with patch.object(LLMClient, "_log_exchange", new=AsyncMock()) as mock_log:
        result = await client.make_request_async("test prompt", user_id="user-1")

    assert result == "hello response"
    provider.chat_completion.assert_awaited_once()
    args, kwargs = provider.chat_completion.call_args
    assert args[0] == "test prompt"
    assert args[1] == "user-1"
    assert "usage_sink" in kwargs
    mock_log.assert_awaited_once()
    _, log_kwargs = mock_log.call_args
    assert log_kwargs["privacy_level"] == "standard"


# ID: 248d93ed-8211-4412-85cf-d235393268b2
async def test_LLMClient_create():
    db = AsyncMock()
    provider = MagicMock()
    provider.model_name = "claude-3-opus"

    resource_config = MagicMock()
    resource_config.get_max_concurrent = AsyncMock(return_value=5)

    config = MagicMock()

    with (
        patch(
            "shared.infrastructure.llm.client.ConfigService.create",
            new=AsyncMock(return_value=config),
        ) as mock_create,
        patch(
            "shared.infrastructure.llm.client.LLMResourceConfig.for_resource",
            new=AsyncMock(return_value=resource_config),
        ) as mock_for_resource,
    ):
        client = await LLMClient.create(db, provider, "anthropic")

    mock_create.assert_awaited_once_with(db)
    mock_for_resource.assert_awaited_once_with(config, "anthropic")

    assert isinstance(client, LLMClient)
    assert client.provider is provider
    assert client.resource_config is resource_config
    assert client.model_name == "claude-3-opus"
    assert client._semaphore is not None
    resource_config.get_max_concurrent.assert_awaited_once()


# ID: e9a8e371-ca50-4658-a596-c5bb2d1c8b32
async def test_LLMClient_make_request_async():
    provider = MagicMock()
    provider.model_name = "test-model"
    provider.context_window = AsyncMock(return_value=None)
    provider.chat_completion = AsyncMock(return_value="completion result")

    resource_config = MagicMock()

    client = LLMClient(provider=provider, resource_config=resource_config)

    client._request_with_retry = AsyncMock(return_value="completion result")
    client._log_exchange = AsyncMock()

    result = await client.make_request_async(
        prompt="test prompt",
        user_id="user-1",
        cognitive_role="assistant",
        privacy_level="standard",
    )

    assert result == "completion result"
    client._request_with_retry.assert_awaited_once()
    client._log_exchange.assert_awaited_once()


import pytest


@pytest.mark.asyncio
# ID: 4f0c9fb9-83e0-4b53-bcfa-8dd6aa4ae6b4
async def test_LLMClient_make_request_with_system_async():
    provider = MagicMock()
    provider.model_name = "test-model"
    provider.context_window = AsyncMock(return_value=None)
    provider.chat_completion = AsyncMock(return_value="mock response")

    resource_config = MagicMock()

    client = LLMClient(provider=provider, resource_config=resource_config)

    client._log_exchange = AsyncMock()
    client._request_with_retry = AsyncMock(return_value="mock response")

    result = await client.make_request_with_system_async(
        prompt="hello",
        system_prompt="constitutional system prompt",
        user_id="test_user",
        max_tokens=100,
        cognitive_role="analyst",
        privacy_level="standard",
    )

    assert result == "mock response"

    client._request_with_retry.assert_awaited_once()
    client._log_exchange.assert_awaited_once()


import pytest


@pytest.mark.asyncio
# ID: 0e07bc01-32b2-4976-a9d9-2d2952d38445
async def test_LLMClient_get_embedding():
    provider = MagicMock()
    provider.model_name = "text-embedding-3-small"
    provider.get_embedding = AsyncMock(return_value=[0.1, 0.2, 0.3])

    resource_config = MagicMock()
    client = LLMClient(provider=provider, resource_config=resource_config)

    client._request_with_retry = AsyncMock(return_value=[0.1, 0.2, 0.3])
    client._log_exchange = AsyncMock()

    result = await client.get_embedding(
        text="hello world",
        cognitive_role="Vectorizer",
        privacy_level="standard",
    )

    assert result == [0.1, 0.2, 0.3]
    client._request_with_retry.assert_awaited_once()
    client._log_exchange.assert_awaited_once()


import pytest


@pytest.mark.asyncio
# ID: 1d7bc046-8db4-4278-8e16-c58dfe05a5ce
async def test_LLMClient_get_embeddings_batch():
    from shared.infrastructure.llm.client import LLMClient

    provider = MagicMock()
    provider.model_name = "test-model"
    provider.context_window = AsyncMock(return_value=None)
    provider.get_embeddings_batch = AsyncMock(return_value=[[0.1, 0.2], [0.3, 0.4]])

    resource_config = MagicMock()

    client = LLMClient(provider=provider, resource_config=resource_config)

    async def _fake_retry(fn, *args, **kwargs):
        return await fn(*args, **kwargs)

    client._request_with_retry = AsyncMock(side_effect=_fake_retry)
    client._log_exchange = AsyncMock()

    texts = ["hello", "world"]

    with patch("shared.infrastructure.llm.client.time.monotonic", return_value=1.0):
        result = await client.get_embeddings_batch(texts)

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    provider.get_embeddings_batch.assert_awaited_once_with(texts, usage_sink={})
    client._request_with_retry.assert_awaited_once()
    client._log_exchange.assert_awaited_once()
