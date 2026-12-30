from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from body.atomic.check_actions import action_check_imports
from shared.governance_token import GovernanceBypassError


# ID: c4ac164b-cc92-4b34-8d0e-e74df3daeefd
def test_action_check_imports():
    # Calling the action directly is blocked by the governance wrapper.
    with pytest.raises(GovernanceBypassError):
        asyncio.run(action_check_imports())

    # Resolve the underlying unwrapped coroutine the governance wrapper guards.
    underlying = getattr(action_check_imports, "__wrapped__", action_check_imports)

    # Success case: no violations
    clean_result = SimpleNamespace(stdout="", stderr="", returncode=0)
    with patch(
        "body.atomic.check_actions.run_command_async",
        new=AsyncMock(return_value=clean_result),
    ) as mock_cmd:
        res = asyncio.run(underlying(core_context=None, write=False))
        assert res.action_id == "check.imports"
        assert res.ok is True
        assert res.data["violations"] == []
        assert res.data["violation_count"] == 0
        assert res.data["rules_checked"] == ["F821", "F401"]
        cmd = mock_cmd.await_args.args[0]
        assert "ruff" in cmd
        assert "--select" in cmd
        assert "F821,F401" in cmd
        assert "--exit-zero" in cmd

    # Violations present
    raw = [
        {
            "filename": "src/foo.py",
            "location": {"row": 12},
            "code": "F401",
            "message": "unused import",
        },
        {
            "filename": "src/bar.py",
            "location": {"row": 3},
            "code": "F821",
            "message": "undefined name",
        },
    ]
    violation_result = SimpleNamespace(stdout=json.dumps(raw), stderr="", returncode=0)
    with patch(
        "body.atomic.check_actions.run_command_async",
        new=AsyncMock(return_value=violation_result),
    ):
        res = asyncio.run(underlying())
        assert res.ok is False
        assert res.data["violation_count"] == 2
        assert res.data["violations"] == [
            {
                "file": "src/foo.py",
                "line": 12,
                "rule": "F401",
                "message": "unused import",
            },
            {
                "file": "src/bar.py",
                "line": 3,
                "rule": "F821",
                "message": "undefined name",
            },
        ]

    # FileNotFoundError -> ruff missing
    with patch(
        "body.atomic.check_actions.run_command_async",
        new=AsyncMock(side_effect=FileNotFoundError("ruff")),
    ):
        res = asyncio.run(underlying())
        assert res.ok is False
        assert "ruff not found" in res.data["error"]
        assert "violation_count" not in res.data

    # JSONDecodeError -> invalid output
    bad_json_result = SimpleNamespace(stdout="not json", stderr="", returncode=0)
    with patch(
        "body.atomic.check_actions.run_command_async",
        new=AsyncMock(return_value=bad_json_result),
    ):
        res = asyncio.run(underlying())
        assert res.ok is False
        assert "Failed to parse ruff output" in res.data["error"]
        assert "violation_count" not in res.data

    # Generic Exception
    with patch(
        "body.atomic.check_actions.run_command_async",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        res = asyncio.run(underlying())
        assert res.ok is False
        assert res.data["error"] == "boom"
        assert "violation_count" not in res.data
