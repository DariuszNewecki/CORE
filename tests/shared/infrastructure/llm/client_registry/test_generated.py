from __future__ import annotations

import pytest

from shared.infrastructure.llm.client_registry import CachedConfigService


# ID: 4df2ac8b-18ab-4e36-accd-dad0e3c49c2b
async def test_CachedConfigService():
    cache = {"api_key": "secret-value", "model": "gpt-4"}
    service = CachedConfigService(cache)

    # Happy path: key present in cache
    assert await service.get("api_key") == "secret-value"
    assert await service.get("model") == "gpt-4"

    # Key missing with default
    assert await service.get("missing") is None
    assert await service.get("missing", default="fallback") == "fallback"

    # Required missing key raises KeyError
    with pytest.raises(KeyError):
        await service.get("missing", required=True)

    # get_secret raises NotImplementedError
    with pytest.raises(NotImplementedError):
        await service.get_secret("api_key")


import asyncio


# ID: d00711c5-1505-4a03-94f0-0f827bd0de2b
def test_CachedConfigService_get():
    cache = {"api_key": "secret-123"}
    service = CachedConfigService(cache)

    result = asyncio.run(service.get("api_key"))

    assert result == "secret-123"


@pytest.mark.asyncio
# ID: 5d2ceef2-dd05-40c8-8859-3d801573ed91
async def test_CachedConfigService_get_secret():
    service = CachedConfigService({"some_key": "some_value"})

    with pytest.raises(NotImplementedError):
        await service.get_secret("my-secret")


from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.llm.client_registry import LLMClientRegistry


@pytest.mark.asyncio
# ID: c6a5d6f1-1ef2-4f6f-9906-cb69b0397a17
async def test_LLMClientRegistry():
    registry = LLMClientRegistry()

    resource = MagicMock()
    resource.name = "test-resource"

    provider = MagicMock()
    provider.model_name = "gpt-test"

    provider_factory = AsyncMock(return_value=provider)

    fake_config_service = MagicMock()
    fake_config_service._cache = {"max_concurrent": 5}

    fake_resource_config = MagicMock()
    fake_resource_config.get_max_concurrent = AsyncMock(return_value=5)

    fake_session_cm = MagicMock()
    fake_session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
    fake_session_cm.__aexit__ = AsyncMock(return_value=None)

    with (
        patch(
            "shared.infrastructure.llm.client_registry.get_session",
            return_value=fake_session_cm,
        ),
        patch(
            "shared.infrastructure.llm.client_registry.ConfigService.create",
            new=AsyncMock(return_value=fake_config_service),
        ),
        patch(
            "shared.infrastructure.llm.client_registry.CachedConfigService",
            return_value=MagicMock(),
        ),
        patch(
            "shared.infrastructure.llm.client_registry.LLMResourceConfig",
            return_value=fake_resource_config,
        ),
        patch(
            "shared.infrastructure.llm.client_registry.LLMClient",
            return_value=MagicMock(),
        ),
    ):
        client_first = await registry.get_or_create_client(resource, provider_factory)
        client_second = await registry.get_or_create_client(resource, provider_factory)

    assert client_first is client_second
    provider_factory.assert_awaited_once_with(resource)
    assert "test-resource" in registry._clients


from types import SimpleNamespace


# ID: a31df941-d1c8-4177-b11c-a41a01e3a976
def test_LLMClientRegistry_get_or_create_client():
    registry = LLMClientRegistry()

    resource = SimpleNamespace(name="test-resource")

    provider = SimpleNamespace(model_name="test-model")
    provider_factory = AsyncMock(return_value=provider)

    fake_config_service = MagicMock()
    fake_config_service._cache = {"max_concurrent": 5}

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
    session_cm.__aexit__ = AsyncMock(return_value=False)

    fake_config_service_cls = MagicMock()
    fake_config_service_cls.create = AsyncMock(return_value=fake_config_service)

    fake_resource_config = MagicMock()
    fake_resource_config.get_max_concurrent = AsyncMock(return_value=3)

    fake_client = MagicMock()

    with (
        patch(
            "shared.infrastructure.llm.client_registry.get_session",
            return_value=session_cm,
        ),
        patch(
            "shared.infrastructure.llm.client_registry.ConfigService",
            fake_config_service_cls,
        ),
        patch(
            "shared.infrastructure.llm.client_registry.CachedConfigService",
            MagicMock(return_value=MagicMock()),
        ),
        patch(
            "shared.infrastructure.llm.client_registry.LLMResourceConfig",
            MagicMock(return_value=fake_resource_config),
        ),
        patch(
            "shared.infrastructure.llm.client_registry.LLMClient",
            MagicMock(return_value=fake_client),
        ),
    ):
        client = asyncio.run(registry.get_or_create_client(resource, provider_factory))

    assert client is fake_client
    provider_factory.assert_awaited_once_with(resource)
    assert isinstance(fake_client._semaphore, asyncio.Semaphore)
    assert registry._clients["test-resource"] is fake_client
