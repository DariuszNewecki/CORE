from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch


# ID: 3623c6b0-7594-4440-9128-0569c0b4762d
def test_OpenAIProvider():
    import asyncio

    from shared.infrastructure.llm.providers.openai import OpenAIProvider

    provider = OpenAIProvider.__new__(OpenAIProvider)
    provider.api_key = "test-key"
    provider.api_url = "https://api.example.com/v1"
    provider.model_name = "gpt-test"
    provider.timeout = 30.0
    provider.headers = provider._prepare_headers()

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "hello back"}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3},
    }
    mock_response.raise_for_status = MagicMock()

    mock_client = MagicMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    usage_sink: dict[str, int] = {}

    with patch(
        "shared.infrastructure.llm.providers.openai.httpx.AsyncClient",
        return_value=mock_client,
    ):
        result = asyncio.run(
            provider.chat_completion(
                prompt="hi",
                user_id="user-123",
                system_prompt="be helpful",
                max_tokens=64,
                usage_sink=usage_sink,
            )
        )

    assert result == "hello back"
    assert usage_sink == {"prompt_tokens": 5, "completion_tokens": 3}
    mock_client.post.assert_awaited_once()


from shared.infrastructure.llm.providers.openai import OpenAIProvider


# ID: e405d528-afe5-4a23-8efe-7c879d81798c
async def test_OpenAIProvider_chat_completion():
    provider = object.__new__(OpenAIProvider)
    provider.api_url = "https://api.example.com/v1"
    provider.model_name = "gpt-4o-mini"
    provider.timeout = 30.0
    provider.headers = {"Authorization": "Bearer test-key"}
    provider._map_response_format = MagicMock(return_value=None)

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": "Hello there!"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    usage_sink: dict[str, int] = {}

    with (
        patch(
            "shared.infrastructure.llm.providers.openai.httpx.AsyncClient",
            return_value=mock_client,
        ),
        patch(
            "shared.infrastructure.llm.providers.openai.load_operational_config",
            return_value=MagicMock(llm=MagicMock(default_max_tokens=256)),
        ),
    ):
        result = await OpenAIProvider.chat_completion(
            provider,
            prompt="Hi",
            user_id="user-123",
            system_prompt="You are helpful.",
            usage_sink=usage_sink,
        )

    assert result == "Hello there!"
    assert usage_sink == {"prompt_tokens": 10, "completion_tokens": 5}
    mock_client.post.assert_awaited_once()
    _, kwargs = mock_client.post.call_args
    assert kwargs["json"]["model"] == "gpt-4o-mini"
    assert kwargs["json"]["user"] == "user-123"


# ID: f7c17c93-52c6-4111-8064-df43322b6bef
async def test_OpenAIProvider_get_embedding():
    provider = MagicMock()
    provider.api_url = "https://api.openai.com/v1"
    provider.model_name = "text-embedding-3-small"
    provider.timeout = 30.0
    provider.headers = {"Authorization": "Bearer test-key"}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "data": [{"embedding": [0.1, 0.2, 0.3]}],
        "usage": {"prompt_tokens": 5},
    }

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)

    mock_client_cm = MagicMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=None)

    usage_sink: dict[str, int] = {}

    with patch(
        "shared.infrastructure.llm.providers.openai.httpx.AsyncClient",
        return_value=mock_client_cm,
    ):
        result = await OpenAIProvider.get_embedding(
            provider, "hello world", usage_sink=usage_sink
        )

    assert result == [0.1, 0.2, 0.3]
    assert usage_sink["prompt_tokens"] == 5
    mock_client.post.assert_awaited_once_with(
        "https://api.openai.com/v1/embeddings",
        headers={"Authorization": "Bearer test-key"},
        json={"model": "text-embedding-3-small", "input": ["hello world"]},
    )
    mock_response.raise_for_status.assert_called_once()
