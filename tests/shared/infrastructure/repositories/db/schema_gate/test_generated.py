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


# ID: d4a243ed-0489-4010-8ace-f9ddf3fa06b2
def test_SchemaGateRefusal():
    from unittest.mock import MagicMock

    from shared.infrastructure.repositories.db.schema_gate import (
        EX_CONFIG,
        SchemaGateRefusal,
    )

    verdict = MagicMock()
    verdict.message = "schema and code disagree"
    verdict.remedy = "python -m migrations apply"

    exc = SchemaGateRefusal(verdict, "api")

    assert exc.exit_code == EX_CONFIG
    assert exc.verdict is verdict
    assert exc.component == "api"
    assert str(exc) == (
        "api refused to start — schema and code disagree. Run: python -m migrations apply"
    )


from shared.infrastructure.repositories.db.schema_gate import SchemaGateVerdict


# ID: 99159f5d-1b02-45cd-a815-ef988ab4d7e0
def test_SchemaGateVerdict_refuses():
    verdict = MagicMock(spec=SchemaGateVerdict)
    verdict.state = "PENDING"
    verdict.refuses = MagicMock(return_value=True)
    assert verdict.refuses() is True


from shared.infrastructure.repositories.db.schema_gate import (
    SchemaGateState,
)


# ID: 13d5bf6f-78ce-4c9b-8c5e-da509aee1444
def test_SchemaGateVerdict():
    ready = SchemaGateVerdict(
        state=SchemaGateState.CURRENT,
        message="schema is current",
    )

    assert ready.refuses is False
    assert ready.message == "schema is current"
    assert ready.remedy is None
    assert ready.details == {}

    pending = SchemaGateVerdict(
        state=SchemaGateState.PENDING,
        message="migrations pending",
        remedy="run migrations",
        details={"count": 3},
    )

    assert pending.refuses is True
    assert pending.remedy == "run migrations"
    assert pending.details == {"count": 3}




# ID: 0db26476-5b93-4c76-b329-50e14d43d977
def test_SchemaGateState():
    assert SchemaGateState.CURRENT.value == "current"
    assert SchemaGateState.PENDING.value == "pending"
    assert SchemaGateState.EMPTY_LEDGER.value == "empty_ledger"
    assert SchemaGateState.CONTRADICTION.value == "contradiction"
    assert SchemaGateState.NO_SCHEMA.value == "no_schema"
    assert SchemaGateState.ASSETS_UNAVAILABLE.value == "assets_unavailable"
    assert SchemaGateState.DB_UNAVAILABLE.value == "db_unavailable"

    assert SchemaGateState("current") is SchemaGateState.CURRENT
    assert SchemaGateState("db_unavailable") is SchemaGateState.DB_UNAVAILABLE

    assert len(list(SchemaGateState)) == 7
