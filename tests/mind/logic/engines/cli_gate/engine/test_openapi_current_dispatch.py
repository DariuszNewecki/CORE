"""cli_gate dispatches openapi_current without walking the Typer registry."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from mind.logic.engines.cli_gate.engine import CliGateEngine, CliNotAuditedError


def test_openapi_current_does_not_need_the_cli() -> None:
    engine = CliGateEngine(path_resolver=MagicMock())
    check = engine._checks["openapi_current"]
    with (
        patch.object(
            engine, "_walk_registry", side_effect=CliNotAuditedError("other tree")
        ) as walk,
        patch.object(check, "verify", return_value=[]) as verify,
    ):
        findings = asyncio.run(
            engine.verify_context(MagicMock(), {"check_type": "openapi_current"})
        )
    assert findings == []
    walk.assert_not_called()
    verify.assert_called_once_with([], {"check_type": "openapi_current"})


def test_openapi_current_crash_is_blocking_not_clean() -> None:
    engine = CliGateEngine(path_resolver=MagicMock())
    check = engine._checks["openapi_current"]
    with patch.object(check, "verify", side_effect=RuntimeError("boom")):
        [finding] = asyncio.run(
            engine.verify_context(MagicMock(), {"check_type": "openapi_current"})
        )
    assert finding.check_id == "cli_gate.openapi_current.error"
    assert "boom" in finding.message
