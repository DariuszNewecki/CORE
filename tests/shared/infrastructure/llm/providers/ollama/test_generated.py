from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.llm.providers.ollama import OllamaProvider


@pytest.mark.asyncio
# ID: 687ca9c2-1bf3-4eb9-a3fd-7e9cd2e92038
async def test_OllamaProvider():
    provider = OllamaProvider.__new__(OllamaProvider)
    provider.api_url = "http://localhost:11434"
    provider.model_name = "llama3"
    provider.timeout = 30.0
    provider.headers = {"Content-Type": "application/json"}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={
            "message": {"content": "Hello back!"},
            "prompt_eval_count": 12,
            "eval_count": 5,
        }
    )

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    usage_sink: dict[str, int] = {}

    with patch(
        "shared.infrastructure.llm.providers.ollama.httpx.AsyncClient",
        return_value=mock_client,
    ):
        result = await provider.chat_completion(
            prompt="Hello",
            user_id="user-1",
            system_prompt="Be helpful.",
            max_tokens=64,
            usage_sink=usage_sink,
        )

    assert result == "Hello back!"
    assert usage_sink["prompt_tokens"] == 12
    assert usage_sink["completion_tokens"] == 5
    mock_client.post.assert_awaited_once()
    _, kwargs = mock_client.post.call_args
    assert kwargs["json"]["model"] == "llama3"
    assert kwargs["json"]["options"]["num_predict"] == 64


# ID: 1b91be1d-31d1-4d1a-84bd-4fe9c18adbde
async def test_OllamaProvider_chat_completion():
    provider = OllamaProvider.__new__(OllamaProvider)
    provider.api_url = "http://localhost:11434"
    provider.model_name = "llama3"
    provider.timeout = 30
    provider.headers = {"Content-Type": "application/json"}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={
            "message": {"content": "Hello there!"},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }
    )

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_cm.__aexit__ = AsyncMock(return_value=None)

    usage_sink: dict[str, int] = {}

    with (
        patch(
            "shared.infrastructure.llm.providers.ollama.httpx.AsyncClient",
            return_value=mock_cm,
        ),
        patch(
            "shared.infrastructure.llm.providers.ollama.load_operational_config",
            return_value=MagicMock(
                llm=MagicMock(default_max_tokens=256),
            ),
        ),
    ):
        result = await provider.chat_completion(
            prompt="Hi",
            user_id="user-1",
            system_prompt="You are a test assistant.",
            max_tokens=128,
            usage_sink=usage_sink,
        )

    assert result == "Hello there!"
    assert usage_sink == {"prompt_tokens": 10, "completion_tokens": 5}
    mock_client.post.assert_awaited_once()
