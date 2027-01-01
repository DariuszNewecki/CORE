from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from shared.governance_token import authorize_execution


# ID: 241e7579-f0de-402f-b981-87020e11a5ef
def test_action_format_code(tmp_path):
    from body.atomic.fix.format_code import action_format_code

    # ---- 1. Normal case: no core_context, format_code succeeds ----
    with patch("body.self_healing.code_style_service.format_code") as mock_fmt:
        with authorize_execution("fix.format"):
            result = asyncio.run(action_format_code(file_path="foo.py", write=True))

    assert result.action_id == "fix.format"
    assert result.ok is True
    assert result.data == {"formatted": True, "write": True}
    assert isinstance(result.duration_sec, float)
    mock_fmt.assert_called_once_with(path="foo.py", write=True, cwd=None)

    # ---- 2. core_context with git_service: cwd passed through, file exists ----
    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / "pkg" / "mod.py"
    target.parent.mkdir()
    target.write_text("x = 1\n")

    ctx = SimpleNamespace(git_service=SimpleNamespace(repo_path=repo))

    with patch("body.self_healing.code_style_service.format_code") as mock_fmt:
        with authorize_execution("fix.format"):
            result = asyncio.run(
                action_format_code(
                    core_context=ctx, file_path="pkg/mod.py", write=False
                )
            )

    assert result.ok is True
    assert result.data == {"formatted": True, "write": False}
    mock_fmt.assert_called_once_with(path="pkg/mod.py", write=False, cwd=repo)

    # ---- 3. Early-return skip: file absent from sandbox worktree ----
    with patch("body.self_healing.code_style_service.format_code") as mock_fmt:
        with authorize_execution("fix.format"):
            result = asyncio.run(
                action_format_code(
                    core_context=ctx, file_path="pkg/missing.py", write=True
                )
            )

    assert result.action_id == "fix.format"
    assert result.ok is True
    assert result.data == {
        "skipped": True,
        "reason": "file_not_in_sandbox",
        "file_path": "pkg/missing.py",
        "write": True,
    }
    mock_fmt.assert_not_called()

    # ---- 4. Failure path: format_code raises, error captured in result ----
    boom = RuntimeError("ruff exploded")
    with patch(
        "body.self_healing.code_style_service.format_code", side_effect=boom
    ) as mock_fmt:
        with authorize_execution("fix.format"):
            result = asyncio.run(action_format_code(file_path="bad.py", write=True))

    assert result.action_id == "fix.format"
    assert result.ok is False
    assert result.data == {"error": "ruff exploded", "write": True}
    mock_fmt.assert_called_once_with(path="bad.py", write=True, cwd=None)
