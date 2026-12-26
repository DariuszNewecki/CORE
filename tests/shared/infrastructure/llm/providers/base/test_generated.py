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


import pytest

from shared.infrastructure.llm.providers.base import AIProvider


@pytest.mark.asyncio
# ID: cb74c763-4311-4f15-be7c-24ed730c0b68
async def test_AIProvider_get_embedding():
    class _ConcreteProvider(AIProvider):
        def _prepare_headers(self):
            return {"Authorization": "Bearer test-key"}

        # ID: 962ee39e-b674-4f9f-9e8f-3134ce9383a2
        async def chat_completion(self, *args, **kwargs):
            raise NotImplementedError

        # ID: 80c0dec0-c975-45da-8fa1-8d27db1c217c
        async def get_embedding(self, text, usage_sink=None):
            if usage_sink is not None:
                usage_sink["prompt_tokens"] = len(text.split())
            return [0.1, 0.2, 0.3]

    with patch(
        "shared.infrastructure.llm.providers.base.load_operational_config"
    ) as mock_config:
        mock_config.return_value.llm.provider_timeout_sec = 30
        provider = _ConcreteProvider(
            api_url="https://api.example.com/",
            model_name="embedding-model",
            api_key="test-key",
        )

        usage_sink: dict[str, int] = {}
        result = await provider.get_embedding("hello world", usage_sink=usage_sink)

        assert result == [0.1, 0.2, 0.3]
        assert usage_sink["prompt_tokens"] == 2


import pytest

from shared.infrastructure.llm.providers.base import AIProvider


@pytest.mark.asyncio
# ID: 7adcb8e7-2175-48f8-b1c2-35ac6d6009de
async def test_AIProvider_get_embeddings_batch():
    class _ConcreteProvider(AIProvider):
        def _prepare_headers(self) -> dict[str, str]:
            return {"Authorization": "Bearer k"}

        # ID: cb27c20e-4925-409e-bf90-a4c06de3dc25
        async def chat_completion(self, *args, **kwargs):
            return None

        # ID: 0cae7be3-88d2-42dc-8405-e4bea8051c04
        async def get_embedding(self, text, usage_sink=None):
            return [0.0]

    with patch(
        "shared.infrastructure.llm.providers.base.load_operational_config"
    ) as mock_config:
        mock_config.return_value.llm.provider_timeout_sec = 30
        provider = _ConcreteProvider(
            api_url="https://api.example.com/",
            model_name="test-model",
            api_key="k",
        )

    fake_vectors = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
    provider.get_embedding = AsyncMock(side_effect=fake_vectors)

    usage_sink: dict[str, int] = {}

    result = await provider.get_embeddings_batch(
        ["hello", "world", "again"], usage_sink=usage_sink
    )

    assert result == fake_vectors
    assert provider.get_embedding.await_count == 3
    assert usage_sink == {}
