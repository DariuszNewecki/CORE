from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from shared.infrastructure.llm.providers.base import AIProvider


# ID: 5dd26535-7b10-4861-bf3b-44be8fa1799b
def test_AIProvider():
    # ID: 60a44af1-4cfe-4b06-ac29-dbd10eb900ee
    class ConcreteProvider(AIProvider):
        def _prepare_headers(self):
            return {"Authorization": f"Bearer {self.api_key or ''}"}

        # ID: a5a0f485-6655-4713-ae7e-9b1feb6a418d
        async def chat_completion(
            self,
            prompt,
            user_id,
            system_prompt="",
            max_tokens=None,
            response_format=None,
            usage_sink=None,
        ):
            return "ok"

        # ID: b116f777-4c62-4fa5-8006-209b34960b28
        async def get_embedding(self, text, usage_sink=None):
            if usage_sink is not None:
                usage_sink["prompt_tokens"] = 1
            return [0.1, 0.2]

    with patch(
        "shared.infrastructure.llm.providers.base.load_operational_config"
    ) as mock_load_config:
        mock_cfg = MagicMock()
        mock_cfg.llm.provider_timeout_sec = 30
        mock_load_config.return_value = mock_cfg

        provider = ConcreteProvider(
            api_url="https://api.example.com/",
            model_name="test-model",
            api_key="secret",
        )

    assert provider.api_url == "https://api.example.com"
    assert provider.model_name == "test-model"
    assert provider.headers == {"Authorization": "Bearer secret"}
    assert provider.timeout is not None

    AsyncMock()
    result = (
        __import__("asyncio")
        .get_event_loop()
        .run_until_complete(provider.get_embeddings_batch(["a", "b"]))
    )
    assert result == [[0.1, 0.2], [0.1, 0.2]]


import asyncio


class _ConcreteProvider(AIProvider):
    def _prepare_headers(self):
        return {"Content-Type": "application/json"}

    # ID: bdc5f885-3003-499f-b42f-aa18e83ef742
    async def get_embedding(self, text: str) -> list[float]:
        return [0.1, 0.2]

    # ID: 190ec2f0-d1c4-41ba-925a-831e5693f4ac
    async def chat_completion(
        self,
        prompt,
        user_id,
        system_prompt="",
        max_tokens=None,
        response_format=None,
        usage_sink=None,
    ):
        return "ok"


# ID: 2be68bb7-098c-4ad0-82b8-33df10a2bb05
def test_AIProvider_chat_completion():
    import inspect

    assert inspect.iscoroutinefunction(AIProvider.chat_completion)

    with patch(
        "shared.infrastructure.llm.providers.base.load_operational_config"
    ) as mock_cfg:
        mock_cfg.return_value.llm.provider_timeout_sec = 30
        provider = _ConcreteProvider(
            api_url="https://api.example.com/",
            model_name="test-model",
            api_key="test-key",
        )

    result = asyncio.get_event_loop().run_until_complete(
        provider.chat_completion(
            prompt="Hello",
            user_id="user-123",
            system_prompt="You are helpful.",
            max_tokens=100,
        )
    )

    assert result == "ok"
