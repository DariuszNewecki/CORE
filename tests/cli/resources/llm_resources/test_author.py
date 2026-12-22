"""`core-admin llm-resources author` only talks to CORE's API."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import typer

from cli.resources.llm_resources import author as mod


DEFINITION = {"name": "r", "env_prefix": "R", "model_name": "m"}


def test_author_reaches_the_api_without_qdrant_or_database_settings(
    tmp_path: Path,
) -> None:
    """2026-12-22: the governor's account has neither setting, and the command
    stopped with "QDRANT_URL is not configured" before it reached the API."""
    path = tmp_path / "def.json"
    path.write_text(json.dumps(DEFINITION))
    ctx = MagicMock(spec=typer.Context)
    ctx.obj = MagicMock(
        qdrant_service=None, cognitive_service=None, auditor_context=None
    )
    ctx.obj.registry.get_qdrant_service = AsyncMock(
        side_effect=ValueError("QDRANT_URL is not configured")
    )
    ctx.obj.registry.get_cognitive_service = AsyncMock(
        side_effect=RuntimeError("DATABASE_URL is not configured")
    )
    client = MagicMock()
    client.llm_resources.author = AsyncMock(
        return_value={"ok": True, "data": {"valid": True, "name": "r"}}
    )
    with patch.object(mod, "CoreApiClient", return_value=client):
        mod.llm_resources_author(ctx, definition_file=path, apply=True)
    client.llm_resources.author.assert_awaited_once_with(
        definition=DEFINITION, write=True
    )
