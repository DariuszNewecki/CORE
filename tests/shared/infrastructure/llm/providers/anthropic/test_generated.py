from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shared.infrastructure.llm.providers.anthropic import AnthropicProvider


# ID: f4035a66-d3b4-4c51-9c69-e807e1a9cb8b
def test_AnthropicProvider():
    provider = AnthropicProvider.__new__(AnthropicProvider)
    provider.api_url = "https://api.anthropic.com"
    provider.model_name = "claude-3-5-sonnet-20240620"
    provider.timeout = 30.0
    provider.api_key = "test-key"
    provider.headers = provider._prepare_headers()

    with patch(
        "shared.infrastructure.llm.providers.anthropic._thinking_setting",
        return_value=None,
    ):
        with patch(
            "shared.infrastructure.llm.providers.anthropic._answer_text",
            return_value="Hello there",
        ) as mock_answer_text:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "content": [{"type": "text", "text": "Hello there"}],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }
            mock_response.raise_for_status = MagicMock()

            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)

            mock_client_cm = MagicMock()
            mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cm.__aexit__ = AsyncMock(return_value=None)

            with patch(
                "shared.infrastructure.llm.providers.anthropic.httpx.AsyncClient",
                return_value=mock_client_cm,
            ):
                usage_sink: dict[str, int] = {}
                result = asyncio.run(
                    provider.chat_completion(
                        prompt="Hi",
                        user_id="user-1",
                        system_prompt="",
                        max_tokens=100,
                        usage_sink=usage_sink,
                    )
                )

                assert result == "Hello there"
                assert usage_sink == {"prompt_tokens": 10, "completion_tokens": 5}
                mock_client.post.assert_awaited_once()
                mock_answer_text.assert_called_once()


from types import SimpleNamespace


# ID: 6a4f4030-aaf8-4280-9756-06c5c8f449ed
def test_AnthropicProvider_chat_completion():
    provider = object.__new__(AnthropicProvider)
    provider.api_url = "https://api.example.com"
    provider.model_name = "claude-test"
    provider.timeout = 30.0
    provider.headers = {"x-api-key": "test-key"}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(
        return_value={
            "content": [{"type": "text", "text": "Hello there"}],
            "usage": {"input_tokens": 12, "output_tokens": 7},
        }
    )

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    usage_sink: dict[str, int] = {}

    with (
        patch(
            "shared.infrastructure.llm.providers.anthropic.httpx.AsyncClient",
            return_value=mock_client,
        ) as mock_client_cls,
        patch(
            "shared.infrastructure.llm.providers.anthropic.load_operational_config",
            return_value=SimpleNamespace(llm=SimpleNamespace(default_max_tokens=256)),
        ),
        patch(
            "shared.infrastructure.llm.providers.anthropic._thinking_setting",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.llm.providers.anthropic._answer_text",
            return_value="Hello there",
        ),
    ):
        result = asyncio.run(
            AnthropicProvider.chat_completion(
                provider,
                prompt="Hi",
                user_id="user-1",
                system_prompt="Be helpful.",
                usage_sink=usage_sink,
            )
        )

    assert result == "Hello there"
    mock_client_cls.assert_called_once_with(timeout=30.0)
    mock_client.post.assert_awaited_once()
    mock_response.raise_for_status.assert_called_once()
    assert usage_sink == {"prompt_tokens": 12, "completion_tokens": 7}


import pytest


# ID: c6251041-f162-4c6c-94d5-54f271998150
async def test_get_embedding() -> None:
    provider = object.__new__(AnthropicProvider)
    with pytest.raises(NotImplementedError, match="does not support embeddings"):
        await AnthropicProvider.get_embedding(provider, "hello world")
