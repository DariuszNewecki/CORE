from __future__ import annotations

from shared.infrastructure.context.models import ContextBuildRequest


# ID: 2f83c850-05b4-4367-b8ea-f882aa5adf7e
def test_ContextBuildRequest():
    req = ContextBuildRequest(goal="build context", trigger="cli", phase="parse")

    assert req.goal == "build context"
    assert req.trigger == "cli"
    assert req.phase == "parse"

    assert req.workflow_id is None
    assert req.stage_id is None

    assert req.target_files == []
    assert req.target_symbols == []
    assert req.target_paths == []

    assert req.include_constitution is True
    assert req.include_policy is True
    assert req.include_symbols is True
    assert req.include_vectors is True
    assert req.include_runtime is True

    assert req.task_type == ""

    req2 = ContextBuildRequest(goal="other", trigger="agent", phase="runtime")
    assert req2.target_files is not req.target_files
