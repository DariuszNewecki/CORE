from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.infrastructure.config_service import ConfigService


@pytest.mark.asyncio
# ID: 3f4ea944-8acf-4d6e-8142-8a5af8540ffd
async def test_ConfigService():
    resources_result = MagicMock()
    resources_result.mappings.return_value = [
        {
            "env_prefix": "DEEPSEEK_CHAT",
            "model_name": "deepseek-chat",
            "api_url": "https://api.example.com",
            "max_concurrent": 5,
            "rate_limit_seconds": 60,
        }
    ]

    system_exec_result = MagicMock()
    system_exec_result.mappings.return_value.fetchone.return_value = {
        "llm_enabled": True,
        "embed_model_revision": "rev-1",
    }

    db = AsyncMock()
    db.execute.side_effect = [resources_result, system_exec_result]

    service = await ConfigService.create(db)

    assert service.db is db
    assert service._cache["deepseek_chat.model_name"] == "deepseek-chat"
    assert service._cache["deepseek_chat.api_url"] == "https://api.example.com"
    assert service._cache["deepseek_chat.max_concurrent"] == "5"
    assert service._cache["deepseek_chat.rate_limit"] == "60"
    assert service._cache["system.llm_enabled"] == "true"
    assert service._cache["llm.enabled"] == "true"
    assert service._cache["LLM_ENABLED"] == "true"
    assert service._cache["embed_model.revision"] == "rev-1"

    assert await service.get("deepseek_chat.model_name") == "deepseek-chat"
    assert await service.get("missing.key", default="fallback") == "fallback"
    assert await service.get("missing.key", "fallback", required=False) == "fallback"
    with pytest.raises(KeyError):
        await service.get("missing.key", required=True)

    assert await service.get_bool("system.llm_enabled") is True


from unittest.mock import patch


# ID: fa73cb9f-56d2-4add-ae41-5f8436765f0f
async def test_ConfigService_create():
    from shared.infrastructure.config_service import ConfigService

    db = AsyncMock()
    preloaded = {"key1": "value1", "key2": 42}

    with patch.object(
        ConfigService,
        "_load_from_typed_tables",
        new=AsyncMock(return_value=preloaded),
    ) as mock_load:
        service = await ConfigService.create(db)

    mock_load.assert_awaited_once_with(db)
    assert isinstance(service, ConfigService)
    assert service.db is db
    assert service._cache == preloaded


# ID: 6fc0fc04-81de-434f-a920-abc6c0e84172
def test_ConfigService_detach():
    db = MagicMock()
    cache: dict = {}
    service = ConfigService(db=db, cache=cache)
    service._secrets_service = MagicMock()

    service.detach()

    assert service.db is None
    assert service._secrets_service is None


# ID: bf0d18e2-f814-4502-a1bc-03574c0c9921
async def test_ConfigService_get_secret():
    db = MagicMock()
    cache: dict = {}
    cs = ConfigService(db, cache)

    mock_secrets_service = MagicMock()
    mock_secrets_service.get_secret = AsyncMock(return_value="super-secret-value")

    with patch(
        "shared.infrastructure.config_service.get_secrets_service",
        new=AsyncMock(return_value=mock_secrets_service),
    ):
        result = await cs.get_secret(
            "MY_SECRET",
            audit_context="role-1",
            resource_name="resource-x",
        )

    assert result == "super-secret-value"
    mock_secrets_service.get_secret.assert_awaited_once_with(
        db,
        "MY_SECRET",
        audit_context="role-1",
        resource_name="resource-x",
    )


import pytest


@pytest.mark.asyncio
# ID: 20965c06-2031-41e6-bad6-607e98b2a664
async def test_ConfigService_get_bool():
    cache = {"my_bool": "true"}
    service = ConfigService(db=None, cache=cache)

    service.get = AsyncMock(return_value="true")

    result = await service.get_bool("my_bool", default=False)

    assert result is True


# ID: 8de7c0e6-6577-44be-b99d-b3d68eb09354
async def test_ConfigService_reloas():
    db = MagicMock()
    cache = {"old": "value"}
    svc = ConfigService(db=db, cache=cache)
    svc._load_from_typed_tables = AsyncMock(return_value={"a": 1, "b": 2})

    await svc.reload()

    svc._load_from_typed_tables.assert_awaited_once_with(db)
    assert svc._cache == {"a": 1, "b": 2}


import pytest

from shared.infrastructure.config_service import LLMResourceConfig


@pytest.mark.asyncio
# ID: 61db22da-0968-4e39-82a7-413653b7fd36
async def test_LLMResourceConfig():
    config = MagicMock()
    config.get = AsyncMock(
        side_effect=lambda key, default=None: {
            "gpt_4.max_concurrent": "5",
            "gpt_4.rate_limit": "1.5",
        }.get(key, default)
    )

    wrapper = await LLMResourceConfig.for_resource(config, "Gpt-4")

    assert wrapper.resource_name == "Gpt-4"
    assert wrapper._prefix == "gpt_4"

    assert await wrapper.get_max_concurrent() == 5
    assert await wrapper.get_rate_limit() == 1.5


# ID: c60dd430-aba9-41a2-be3f-a9f133424cc2
async def test_LLMResourceConfig_for_resource():
    config = MagicMock()
    result = await LLMResourceConfig.for_resource(config, "GPT-4o")

    assert isinstance(result, LLMResourceConfig)
    assert result.config is config
    assert result.resource_name == "GPT-4o"
    assert result._prefix == "gpt_4o"


import pytest


@pytest.mark.asyncio
# ID: 3f5e47a7-170b-4984-8246-fc393c3ad64b
async def test_LLMResourceConfig_get_model_name():
    config = MagicMock()
    config.get = AsyncMock(return_value="gpt-4o")
    resource_config = LLMResourceConfig(config=config, resource_name="My-Resource")
    resource_config.get_model_name = AsyncMock(return_value="gpt-4o")

    result = await resource_config.get_model_name()

    assert result == "gpt-4o"
    resource_config.get_model_name.assert_awaited_once()


import pytest


@pytest.mark.asyncio
# ID: 3e019a35-2d89-4edc-9595-7cc3dd7e2c77
async def test_LLMResourceConfig_get_max_concurrent():
    config = MagicMock()
    config.get = AsyncMock(return_value="8")

    resource = LLMResourceConfig(config=config, resource_name="My-LLM")

    result = await resource.get_max_concurrent()

    assert result == 8
    config.get.assert_awaited_once_with("my_llm.max_concurrent")


import pytest


@pytest.mark.asyncio
# ID: e1bab182-4f34-45e2-9299-41e3fb27457b
async def test_LLMResourceConfig_get_rate_limit():
    config = MagicMock()
    config.get = AsyncMock(return_value="1.5")

    resource = LLMResourceConfig(config=config, resource_name="My-LLM")

    result = await resource.get_rate_limit()

    assert result == 1.5
    config.get.assert_awaited_once_with("my_llm.rate_limit")


import pytest

from shared.infrastructure.config_service import config_service


@pytest.mark.asyncio
# ID: 05cd4b03-6d15-4c40-9efb-e17a24a92eb6
async def test_config_service():
    db = MagicMock()
    expected = MagicMock()

    with patch(
        "shared.infrastructure.config_service.ConfigService.create",
        new=AsyncMock(return_value=expected),
    ) as mock_create:
        result = await config_service(db)

    mock_create.assert_awaited_once_with(db)
    assert result is expected


# ID: 8cc83b6d-81e5-4294-b869-4f0101295067
async def test_ConfigService_reload():
    db = MagicMock()
    cache: dict = {"old": "value"}
    service = ConfigService(db=db, cache=cache)

    loaded = {"key": "value"}
    service._load_from_typed_tables = AsyncMock(return_value=loaded)

    result = await service.reload()

    assert result is None
    service._load_from_typed_tables.assert_awaited_once_with(db)
    assert service._cache == loaded
