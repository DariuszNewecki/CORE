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
