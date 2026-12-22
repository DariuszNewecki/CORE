from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.repositories.db.schema_gate import run_startup_schema_gate


@pytest.mark.asyncio
# ID: 868d3dc6-e82e-469a-9851-64fad778ab99
async def test_run_startup_schema_gate():
    verdict = MagicMock()
    verdict.refuses = False
    verdict.state = MagicMock()
    verdict.message = "schema is current"

    with patch(
        "shared.infrastructure.repositories.db.schema_gate.evaluate_schema_gate",
        new=AsyncMock(return_value=verdict),
    ) as mock_evaluate:
        result = await run_startup_schema_gate("CORE API", session_factory=MagicMock())

    mock_evaluate.assert_awaited_once()
    assert result is verdict


import pytest

from shared.infrastructure.repositories.db.schema_gate import evaluate_schema_gate


# ID: 89920a48-ba7a-4ab7-9733-e5a0bec2cc7f
async def test_evaluate_schema_gate():
    mock_assets = MagicMock()
    mock_assets.origin = "infra/migrations"
    mock_manifest = MagicMock()

    mock_inspection = MagicMock()
    mock_inspection.schema_present = True
    mock_inspection.empty_ledger_on_populated_schema = False
    mock_inspection.probe_failures = []
    mock_inspection.pending = []
    mock_inspection.applied = ["0001_init", "0002_features"]

    with (
        patch(
            "shared.infrastructure.repositories.db.schema_gate.resolve_migration_assets",
            return_value=mock_assets,
        ),
        patch(
            "shared.infrastructure.repositories.db.schema_gate.load_manifest",
            return_value=mock_manifest,
        ),
        patch(
            "shared.infrastructure.repositories.db.schema_gate.inspect_ledger",
            new=AsyncMock(return_value=mock_inspection),
        ),
    ):
        verdict = await evaluate_schema_gate()

    assert verdict.state.name == "CURRENT"
    assert "2 migrations recorded" in verdict.message
    assert "infra/migrations" in verdict.message
