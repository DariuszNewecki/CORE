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
