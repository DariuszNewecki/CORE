from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.diagnostic_service import DiagnosticService


@pytest.mark.asyncio
# ID: 29572284-293e-4f04-b7b9-4e80f639a09e
async def test_DiagnosticService(tmp_path):
    service = DiagnosticService(tmp_path)

    # --- check_file_system happy path: all roots exist ---
    for p in [
        tmp_path / "src",
        tmp_path / "prompts",
        tmp_path / "sql",
    ]:
        p.mkdir(parents=True, exist_ok=True)

    mock_path_resolver = MagicMock()
    mock_path_resolver.prompts_dir = tmp_path / "prompts"

    with (
        patch(
            "shared.infrastructure.diagnostic_service.intent_root_for",
            return_value=tmp_path / "intents",
        ) as mock_intent,
        patch(
            "shared.infrastructure.diagnostic_service.PathResolver",
            return_value=mock_path_resolver,
        ),
    ):
        (tmp_path / "intents").mkdir(exist_ok=True)
        errors = service.check_file_system()

    assert errors == []
    mock_intent.assert_called_once_with(tmp_path)

    # --- check_connectivity happy path ---
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()

    class _AsyncCtx:
        async def __aenter__(self):
            return mock_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    mock_q_client = AsyncMock()
    mock_q_client.get_collections = AsyncMock()
    mock_q_service = MagicMock()
    mock_q_service.client = mock_q_client

    mock_settings = MagicMock()
    mock_settings.DATABASE_URL = "postgresql://localhost/db"
    mock_settings.QDRANT_URL = "http://localhost:6333"
    mock_settings.CORE_MASTER_KEY = "secret"

    with (
        patch(
            "shared.infrastructure.diagnostic_service.get_session",
            return_value=_AsyncCtx(),
        ) as mock_get_session,
        patch(
            "shared.infrastructure.diagnostic_service.QdrantService",
            return_value=mock_q_service,
        ) as mock_qdrant_service,
        patch(
            "shared.infrastructure.diagnostic_service.settings",
            mock_settings,
        ),
        patch(
            "shared.infrastructure.diagnostic_service.text",
            lambda s: s,
        ),
    ):
        results = await service.check_connectivity()

    assert results["database"]["ok"] is True
    assert results["qdrant"]["ok"] is True
    assert results["environment"]["ok"] is True

    mock_get_session.assert_called_once()
    mock_qdrant_service.assert_called_once()
    mock_q_client.get_collections.assert_awaited_once()
    mock_session.execute.assert_awaited_once()


from pathlib import Path

import pytest


# ID: 86038e1d-72da-4d42-8943-554cc08f838c
def test_DiagnosticService_check_connectivity():
    from shared.infrastructure.diagnostic_service import DiagnosticService

    service = DiagnosticService(repo_root=Path("."))

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=None)

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=False)

    mock_qdrant = MagicMock()
    mock_qdrant.client = MagicMock()
    mock_qdrant.client.get_collections = AsyncMock(return_value=MagicMock())

    mock_settings = MagicMock()
    mock_settings.DATABASE_URL = "postgresql://localhost/db"
    mock_settings.QDRANT_URL = "http://localhost:6333"
    mock_settings.CORE_MASTER_KEY = "secret"

    with (
        patch(
            "shared.infrastructure.diagnostic_service.get_session",
            return_value=mock_cm,
        ),
        patch(
            "shared.infrastructure.diagnostic_service.QdrantService",
            return_value=mock_qdrant,
        ),
        patch(
            "shared.infrastructure.diagnostic_service.settings",
            mock_settings,
        ),
    ):
        import asyncio

        results = asyncio.run(service.check_connectivity())

    assert results["database"]["ok"] is True
    assert results["qdrant"]["ok"] is True
    assert results["environment"]["ok"] is True


# ID: 7c4331a3-af86-401d-b71d-5cbe05331981
def test_DiagnosticService_check_file_system(tmp_path):
    service = DiagnosticService(tmp_path)

    prompts_dir = tmp_path / "prompts"
    intent_root = tmp_path / "intent"

    fake_resolver = MagicMock()
    fake_resolver.prompts_dir = prompts_dir

    with (
        patch(
            "shared.infrastructure.diagnostic_service.intent_root_for",
            return_value=intent_root,
        ),
        patch(
            "shared.infrastructure.diagnostic_service.PathResolver",
            return_value=fake_resolver,
        ),
    ):
        errors = service.check_file_system()

    assert errors == [
        "MISSING: src",
        "MISSING: intent",
        "MISSING: prompts",
        "MISSING: sql",
    ]
