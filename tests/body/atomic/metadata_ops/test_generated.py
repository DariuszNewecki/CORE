from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from body.atomic.metadata_ops import action_tag_metadata
from shared.governance_token import authorize_execution


# ID: f5bb6e47-ac12-413f-87dd-0c97a0e7881e
def test_action_tag_metadata(tmp_path):
    # ---- Arrange shared fakes ----
    repo_path = tmp_path
    target_file = repo_path / "src" / "example.py"
    target_file.parent.mkdir(parents=True, exist_ok=True)
    original_code = "x = 1\n"
    target_file.write_text(original_code, encoding="utf-8")

    git_service = MagicMock()
    git_service.repo_path = repo_path
    git_service.is_git_repo.return_value = True

    file_handler = MagicMock()

    core_context = MagicMock()
    core_context.git_service = git_service
    core_context.file_handler = file_handler

    new_code = "x = 1  # comment\n"

    # ---- Case 1: normal successful write path ----
    with (
        patch(
            "mind.logic.engines.ast_gate.checks.metadata_checks.verify_metadata_only_diff",
            return_value=[],
        ) as mock_verify,
        authorize_execution("file.tag_metadata"),
    ):
        result = asyncio.run(
            action_tag_metadata(
                file_path="src/example.py",
                code=new_code,
                core_context=core_context,
                write=True,
                allowed_operations=["comment.insert"],
                max_comment_length=80,
            )
        )

    assert result.ok is True
    assert result.action_id == "file.tag_metadata"
    assert result.data["path"] == "src/example.py"
    assert result.data["written"] is True
    assert result.data["proof"] == "normalized_ast_identical"
    assert result.data["code"] == new_code
    mock_verify.assert_called_once_with(
        original_code,
        new_code,
        {"max_comment_length": 80, "allowed_operations": ["comment.insert"]},
    )
    file_handler.write_runtime_text.assert_called_once_with(
        "src/example.py", new_code, impact=result.impact.value
    )
    git_service.add.assert_called_once_with("src/example.py")

    # ---- Case 2: file not found (early return, ok=False) ----
    file_handler.reset_mock()
    git_service.reset_mock()
    with authorize_execution("file.tag_metadata"):
        result_missing = asyncio.run(
            action_tag_metadata(
                file_path="src/does_not_exist.py",
                code=new_code,
                core_context=core_context,
                write=True,
            )
        )
    assert result_missing.ok is False
    assert "File not found" in result_missing.data["error"]
    file_handler.write_runtime_text.assert_not_called()

    # ---- Case 3: no change short-circuit ----
    file_handler.reset_mock()
    git_service.reset_mock()
    with authorize_execution("file.tag_metadata"):
        result_no_change = asyncio.run(
            action_tag_metadata(
                file_path="src/example.py",
                code=original_code,
                core_context=core_context,
                write=True,
            )
        )
    assert result_no_change.ok is True
    assert result_no_change.data["written"] is False
    assert result_no_change.data["reason"] == "no_change"
    file_handler.write_runtime_text.assert_not_called()

    # ---- Case 4: metadata proof failed ----
    file_handler.reset_mock()
    git_service.reset_mock()
    with (
        patch(
            "mind.logic.engines.ast_gate.checks.metadata_checks.verify_metadata_only_diff",
            return_value=["logic change detected"],
        ),
        authorize_execution("file.tag_metadata"),
    ):
        result_violation = asyncio.run(
            action_tag_metadata(
                file_path="src/example.py",
                code=new_code,
                core_context=core_context,
                write=True,
            )
        )
    assert result_violation.ok is False
    assert result_violation.data["error"] == "Metadata proof failed"
    assert result_violation.data["violations"] == ["logic change detected"]
    file_handler.write_runtime_text.assert_not_called()

    # ---- Case 5: exception caught and returned as failed ActionResult ----
    file_handler.reset_mock()
    with (
        patch(
            "mind.logic.engines.ast_gate.checks.metadata_checks.verify_metadata_only_diff",
            return_value=[],
        ),
        patch.object(git_service, "is_git_repo", side_effect=RuntimeError("boom")),
        authorize_execution("file.tag_metadata"),
    ):
        result_exc = asyncio.run(
            action_tag_metadata(
                file_path="src/example.py",
                code=new_code,
                core_context=core_context,
                write=True,
            )
        )
    assert result_exc.ok is False
    assert result_exc.data["error"] == "boom"
    assert result_exc.data["path"] == "src/example.py"
