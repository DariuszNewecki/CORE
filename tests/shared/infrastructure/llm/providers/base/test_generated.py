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
