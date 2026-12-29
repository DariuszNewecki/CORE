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


# ID: fd216e95-807c-4fc0-ade4-3b86700d1d5f
async def test_OllamaProvider_get_embedding() -> None:
    provider = object.__new__(OllamaProvider)
    provider.api_url = "http://localhost:11434"
    provider.model_name = "nomic-embed-text"
    provider.timeout = 30.0
    provider.headers = {"Content-Type": "application/json"}

    expected_vec = [0.1, 0.2, 0.3, 0.4, 0.5]

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(return_value={"embeddings": [expected_vec]})

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)

    mock_client_cm = MagicMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "shared.infrastructure.llm.providers.ollama.httpx.AsyncClient",
        return_value=mock_client_cm,
    ):
        result = await provider.get_embedding("hello world")

    assert result == expected_vec
    mock_client.post.assert_awaited_once()
    args, kwargs = mock_client.post.call_args
    assert args[0] == "http://localhost:11434/api/embed"
    assert kwargs["json"]["model"] == "nomic-embed-text"
    assert kwargs["json"]["input"] == "hello world"


import pytest


@pytest.mark.asyncio
# ID: 394b1c7a-5902-4a39-b148-3279438406c1
async def test_OllamaProvider_get_embeddings_batch():
    provider = object.__new__(OllamaProvider)
    provider.api_url = "http://localhost:11434"
    provider.model_name = "nomic-embed-text"
    provider.timeout = 30.0
    provider.headers = {"Content-Type": "application/json"}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={
            "embeddings": [[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8]],
            "prompt_eval_count": 42,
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
        result = await provider.get_embeddings_batch(
            ["hello", "world"], usage_sink=usage_sink
        )

    assert result == [[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8]]
    assert usage_sink == {"prompt_tokens": 42}
    mock_client.post.assert_awaited_once()
    args, kwargs = mock_client.post.call_args
    assert args[0] == "http://localhost:11434/api/embed"
    assert kwargs["json"]["model"] == "nomic-embed-text"
    assert kwargs["json"]["input"] == ["hello", "world"]
