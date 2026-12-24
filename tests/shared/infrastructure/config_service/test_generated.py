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
