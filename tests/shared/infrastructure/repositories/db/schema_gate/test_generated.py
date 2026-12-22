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
