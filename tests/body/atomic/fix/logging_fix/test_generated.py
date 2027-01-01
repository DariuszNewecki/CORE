from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from body.atomic.fix.logging_fix import action_fix_logging
from shared.governance_token import authorize_execution


# ID: 1e1d4992-c4e4-4598-8a79-7ef8ae6b2d25
def test_action_fix_logging():
    # --- Early return: file_handler is None ---
    ctx_no_fh = MagicMock()
    ctx_no_fh.file_handler = None

    with authorize_execution("fix.logging"):
        result_no_fh = asyncio.run(action_fix_logging(ctx_no_fh, write=False))

    assert result_no_fh.action_id == "fix.logging"
    assert result_no_fh.ok is False
    assert result_no_fh.data == {"error": "file_handler not initialized"}

    # --- Success path: dry_run when write=False ---
    ctx = MagicMock()
    ctx.file_handler = MagicMock()
    ctx.git_service.repo_path = "/fake/repo"

    mock_fixer_instance = MagicMock()
    mock_fixer_instance.fix_all = MagicMock(return_value={"fixed": 3})

    with patch(
        "body.self_healing.logging_service.LoggingFixer",
        return_value=mock_fixer_instance,
    ) as mock_fixer_cls:
        with authorize_execution("fix.logging"):
            result_ok = asyncio.run(action_fix_logging(ctx, write=False))

    mock_fixer_cls.assert_called_once_with(
        repo_root="/fake/repo",
        file_handler=ctx.file_handler,
        dry_run=True,
    )
    mock_fixer_instance.fix_all.assert_called_once()
    assert result_ok.action_id == "fix.logging"
    assert result_ok.ok is True
    assert result_ok.data == {"fixed": 3}

    # --- Success path with write=True ---
    mock_fixer_instance2 = MagicMock()
    mock_fixer_instance2.fix_all = MagicMock(return_value={"fixed": 1})

    with patch(
        "body.self_healing.logging_service.LoggingFixer",
        return_value=mock_fixer_instance2,
    ) as mock_fixer_cls2:
        with authorize_execution("fix.logging"):
            result_write = asyncio.run(action_fix_logging(ctx, write=True))

    mock_fixer_cls2.assert_called_once_with(
        repo_root="/fake/repo",
        file_handler=ctx.file_handler,
        dry_run=False,
    )
    assert result_write.action_id == "fix.logging"
    assert result_write.ok is True
    assert result_write.data == {"fixed": 1}

    # --- Exception from fix_all is caught and returned ---
    mock_fixer_instance3 = MagicMock()
    mock_fixer_instance3.fix_all = MagicMock(side_effect=RuntimeError("boom"))

    with patch(
        "body.self_healing.logging_service.LoggingFixer",
        return_value=mock_fixer_instance3,
    ):
        with authorize_execution("fix.logging"):
            result_err = asyncio.run(action_fix_logging(ctx, write=False))

    assert result_err.action_id == "fix.logging"
    assert result_err.ok is False
    assert result_err.data == {"error": "boom"}
