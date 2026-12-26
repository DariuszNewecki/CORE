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
