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
