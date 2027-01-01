from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.fix.settings_access import action_fix_settings_access
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


@pytest.mark.asyncio
# ID: 7223e87f-9c7f-4ad9-994b-8a76eacf0c3a
async def test_action_fix_settings_access():
    repo_path = Path("/tmp/repo")

    core_context = MagicMock()
    core_context.git_service = MagicMock()
    core_context.git_service.repo_path = repo_path

    # --- Normal case: write=True -> dry_run=False, layers forwarded ---
    mock_refactor = AsyncMock(
        return_value={"result_counts": {"rewritten": 3}, "layers": ["a", "b"]}
    )
    with patch(
        "body.maintenance.refactor_settings_access.refactor_settings_access",
        mock_refactor,
    ):
        with authorize_execution("fix.settings_access"):
            result = await action_fix_settings_access(
                core_context, write=True, layers=["a", "b"]
            )

        mock_refactor.assert_awaited_once_with(
            repo_path=repo_path,
            layers=["a", "b"],
            dry_run=False,
        )
        assert isinstance(result, ActionResult)
        assert result.action_id == "fix.settings_access"
        assert result.ok is True
        assert result.data["results"] == {
            "result_counts": {"rewritten": 3},
            "layers": ["a", "b"],
        }
        assert result.data["write"] is True
        assert result.data["layers"] == ["a", "b"]
        assert isinstance(result.duration_sec, float)
        assert result.duration_sec >= 0.0

    # --- Default case: write=False -> dry_run=True, layers None ---
    mock_refactor_default = AsyncMock(return_value={"changed": []})
    with patch(
        "body.maintenance.refactor_settings_access.refactor_settings_access",
        mock_refactor_default,
    ):
        with authorize_execution("fix.settings_access"):
            result_default = await action_fix_settings_access(core_context)

        mock_refactor_default.assert_awaited_once_with(
            repo_path=repo_path,
            layers=None,
            dry_run=True,
        )
        assert result_default.ok is True
        assert result_default.data["results"] == {"changed": []}
        assert result_default.data["write"] is False
        assert result_default.data["layers"] is None

    # --- Failure case: wrapped function raises -> ok=False, error surfaced ---
    mock_refactor_error = AsyncMock(side_effect=RuntimeError("boom on layer a"))
    with patch(
        "body.maintenance.refactor_settings_access.refactor_settings_access",
        mock_refactor_error,
    ):
        with authorize_execution("fix.settings_access"):
            result_error = await action_fix_settings_access(
                core_context, write=True, layers=["a"]
            )

        mock_refactor_error.assert_awaited_once_with(
            repo_path=repo_path,
            layers=["a"],
            dry_run=False,
        )
        assert isinstance(result_error, ActionResult)
        assert result_error.action_id == "fix.settings_access"
        assert result_error.ok is False
        assert result_error.data["error"] == "boom on layer a"
        assert result_error.data["write"] is True
        assert result_error.data["layers"] == ["a"]
        assert "results" not in result_error.data
        assert isinstance(result_error.duration_sec, float)
        assert result_error.duration_sec >= 0.0
