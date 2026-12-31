from __future__ import annotations

import pytest

from body.atomic.test_actions import action_test_execute
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


# ID: c9b43ef2-6eec-4e11-99c3-099faccde7f1
def test_action_test_execute():
    from unittest.mock import AsyncMock, patch

    sentinel = ActionResult(
        action_id="test.execute",
        ok=True,
        data={"passed": 3},
        duration_sec=0.5,
        impact=None,
        logs=["ok"],
        warnings=[],
        suggestions=[],
    )

    with patch(
        "body.atomic.test_actions.run_tests",
        new=AsyncMock(return_value=sentinel),
    ) as mock_run_tests:
        # Normal case: authorized call delegates to run_tests with no kwargs.
        with authorize_execution("test.execute"):
            result = __import__("asyncio").run(action_test_execute())

        assert result is sentinel
        assert result.ok is True
        assert result.action_id == "test.execute"
        assert result.data == {"passed": 3}
        mock_run_tests.assert_awaited_once_with()

    # Failure case: run_tests raising propagates out of the dispatch wrapper.
    boom = RuntimeError("pytest blew up")

    with patch(
        "body.atomic.test_actions.run_tests",
        new=AsyncMock(side_effect=boom),
    ) as mock_run_tests_fail:
        with authorize_execution("test.execute"):
            with pytest.raises(RuntimeError) as excinfo:
                __import__("asyncio").run(action_test_execute())

        assert excinfo.value is boom
        mock_run_tests_fail.assert_awaited_once_with()

    # Unauthorized call raises GovernanceBypassError before delegation.
    mock_unauth = AsyncMock(return_value=sentinel)
    with patch("body.atomic.test_actions.run_tests", new=mock_unauth):
        with pytest.raises(Exception):
            __import__("asyncio").run(action_test_execute())

        mock_unauth.assert_not_awaited()


from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.test_actions import action_test_sandbox_validate
from shared.action_types import ActionImpact


# ID: 976326f8-e405-459d-8ab2-304c0c4d68bd
def test_action_test_sandbox_validate():
    import asyncio

    async def _run():
        # --- Case 1: no source_file and no test_file -> early return error ---
        with authorize_execution("test.sandbox_validate"):
            res = await action_test_sandbox_validate()

        assert res.ok is False
        assert res.action_id == "test.sandbox_validate"
        assert res.impact is ActionImpact.WRITE_DATA
        assert "source_file" in res.data["error"]
        assert "test_file" in res.data["error"]

        # --- Case 2: source_file only -> derived test path, run_tests called,
        #             success passthrough ---
        ok_result = ActionResult(
            action_id="test.sandbox_validate",
            ok=True,
            data={"summary": "1 passed"},
            duration_sec=1.0,
            impact=ActionImpact.WRITE_DATA,
        )
        mock_run = AsyncMock(return_value=ok_result)

        with (
            patch("body.atomic.test_actions.run_tests", mock_run),
            patch(
                "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
                return_value="tests/test_derived.py",
            ) as mock_map,
        ):
            with authorize_execution("test.sandbox_validate"):
                res = await action_test_sandbox_validate(source_file="src/body/foo.py")

        mock_map.assert_called_once_with("src/body/foo.py")
        assert mock_run.await_count == 1
        _, call_kwargs = mock_run.call_args
        assert call_kwargs["target"] == "tests/test_derived.py"
        assert call_kwargs["action_id"] == "test.sandbox_validate"
        assert call_kwargs["repo_root"] is None
        assert res.ok is True
        assert "violations" not in res.data

        # --- Case 3: explicit test_file overrides mapping + core_context
        #             threads hermetic worktree repo_path to run_tests ---
        mock_run = AsyncMock(return_value=ok_result)
        mock_ctx = MagicMock()
        mock_ctx.git_service.repo_path = "/tmp/worktree"

        with (
            patch("body.atomic.test_actions.run_tests", mock_run),
            patch(
                "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
                return_value="SHOULD_NOT_BE_USED",
            ) as mock_map,
        ):
            with authorize_execution("test.sandbox_validate"):
                res = await action_test_sandbox_validate(
                    source_file="src/body/foo.py",
                    test_file="tests/test_explicit.py",
                    core_context=mock_ctx,
                )

        mock_map.assert_not_called()
        assert mock_run.await_count == 1
        _, call_kwargs = mock_run.call_args
        assert call_kwargs["target"] == "tests/test_explicit.py"
        assert call_kwargs["repo_root"] == "/tmp/worktree"
        assert res.ok is True

        # --- Case 4: run_tests failure -> violations synthesized ---
        fail_result = ActionResult(
            action_id="test.sandbox_validate",
            ok=False,
            data={"summary": "1 failed, 0 passed"},
            duration_sec=2.0,
            impact=ActionImpact.WRITE_DATA,
        )
        mock_run = AsyncMock(return_value=fail_result)

        with patch("body.atomic.test_actions.run_tests", mock_run):
            with authorize_execution("test.sandbox_validate"):
                res = await action_test_sandbox_validate(test_file="tests/test_bad.py")

        assert res.ok is False
        assert "violations" in res.data
        violations = res.data["violations"]
        assert len(violations) == 1
        v = violations[0]
        assert v["file"] == "tests/test_bad.py"
        assert v["rule"] == "test.generated.must_execute"
        assert "1 failed, 0 passed" in v["message"]

        # --- Case 5: run_tests failure without summary -> "unknown failure" ---
        fail_result_no_summary = ActionResult(
            action_id="test.sandbox_validate",
            ok=False,
            data={},
            duration_sec=0.5,
            impact=ActionImpact.WRITE_DATA,
        )
        mock_run = AsyncMock(return_value=fail_result_no_summary)

        with patch("body.atomic.test_actions.run_tests", mock_run):
            with authorize_execution("test.sandbox_validate"):
                res = await action_test_sandbox_validate(test_file="tests/test_bad2.py")

        assert res.ok is False
        v = res.data["violations"][0]
        assert "unknown failure" in v["message"]
        assert v["file"] == "tests/test_bad2.py"

    asyncio.run(_run())


from pathlib import Path

from body.atomic.test_actions import action_test_candidate_validate


# ID: 23f549a9-770c-4e36-a813-325a352353a5
async def test_action_test_candidate_validate():
    # ---- Failure 1: missing core_context ----
    with authorize_execution("test.candidate_validate"):
        res = await action_test_candidate_validate(
            source_file="src/body/mod.py",
            target_path="tests/test_mod.py",
            candidate_content="def test_x():\n    assert True\n",
        )
    assert res.ok is False
    assert res.action_id == "test.candidate_validate"
    assert res.data["error"] == "core_context with file_handler is required"

    # ---- Failure 2: core_context present but file_handler is None ----
    ctx_no_fh = MagicMock()
    ctx_no_fh.file_handler = None
    with authorize_execution("test.candidate_validate"):
        res = await action_test_candidate_validate(
            source_file="src/body/mod.py",
            target_path="tests/test_mod.py",
            candidate_content="def test_x():\n    assert True\n",
            core_context=ctx_no_fh,
        )
    assert res.ok is False
    assert res.data["error"] == "core_context with file_handler is required"

    # Build a fake context with repo path
    repo_root = Path("/repo")
    fake_fh = MagicMock()
    fake_fh.repo_path = repo_root
    fake_git = MagicMock()
    fake_git.repo_path = repo_root
    ctx = MagicMock()
    ctx.file_handler = fake_fh
    ctx.git_service = fake_git

    # We need PathResolver(...).tmp_dir to be a real path under repo_root
    # so PathResolver(...).tmp_dir.relative_to(repo_root) works.
    # Patch PathResolver at the module where it's imported.
    fake_resolver = MagicMock()
    fake_resolver.tmp_dir = repo_root / "var" / "tmp" / "candidate_validate"
    # Actually action_test_actions does PathResolver(file_handler.repo_path).tmp_dir.relative_to(file_handler.repo_path)
    # We want tmp_dir to be a subpath of repo_root so relative_to succeeds.
    fake_resolver.tmp_dir = repo_root / "var" / "tmp"
    with patch("body.atomic.test_actions.PathResolver", return_value=fake_resolver):
        # ---- Failure 3: ruff lint errors ----
        with patch(
            "body.atomic.test_actions.ToolRunner.ruff_unfixable_errors",
            return_value="E721: use isinstance\n",
        ):
            with authorize_execution("test.candidate_validate"):
                res = await action_test_candidate_validate(
                    source_file="src/body/mod.py",
                    target_path="tests/test_mod.py",
                    candidate_content="def test_x():\n    assert type(1) == int\n",
                    core_context=ctx,
                )
        assert res.ok is False
        assert res.action_id == "test.candidate_validate"
        assert "Candidate fails ruff check" in res.data["error"]
        assert res.data["violations"][0]["rule"] == "test.candidate.must_lint"
        assert res.data["source_file"] == "src/body/mod.py"
        assert res.data["target_path"] == "tests/test_mod.py"

        # ---- Failure 4: run_tests fails ----
        run_tests_result = ActionResult(
            action_id="test.candidate_validate",
            ok=False,
            data={"summary": "1 failed"},
        )
        with (
            patch(
                "body.atomic.test_actions.ToolRunner.ruff_unfixable_errors",
                return_value="",
            ),
            patch(
                "body.atomic.test_actions.run_tests",
                new=AsyncMock(return_value=run_tests_result),
            ),
        ):
            with authorize_execution("test.candidate_validate"):
                res = await action_test_candidate_validate(
                    source_file="src/body/mod.py",
                    target_path="tests/test_mod.py",
                    candidate_content="def test_x():\n    assert False\n",
                    core_context=ctx,
                )
        assert res.ok is False
        assert res.data["violations"][0]["rule"] == "test.candidate.must_execute"
        assert "1 failed" in res.data["violations"][0]["message"]
        assert res.data["source_file"] == "src/body/mod.py"
        assert res.data["target_path"] == "tests/test_mod.py"

        # ---- Normal case: run_tests ok, sibling check ok ----
        run_tests_result_ok = ActionResult(
            action_id="test.candidate_validate",
            ok=True,
            data={"summary": "passed"},
        )
        sibling_result = ActionResult(
            action_id="test.candidate_validate",
            ok=True,
            data={"summary": "passed", "siblings": "ok"},
        )
        with (
            patch(
                "body.atomic.test_actions.ToolRunner.ruff_unfixable_errors",
                return_value="",
            ),
            patch(
                "body.atomic.test_actions.run_tests",
                new=AsyncMock(return_value=run_tests_result_ok),
            ),
            patch(
                "body.atomic.test_actions._check_candidate_against_siblings",
                new=AsyncMock(return_value=sibling_result),
            ),
        ):
            with authorize_execution("test.candidate_validate"):
                res = await action_test_candidate_validate(
                    source_file="src/body/mod.py",
                    target_path="tests/test_mod.py",
                    candidate_content="def test_x():\n    assert True\n",
                    core_context=ctx,
                )
        assert res.ok is True
        assert res.data["source_file"] == "src/body/mod.py"
        assert res.data["target_path"] == "tests/test_mod.py"

    # ---- prove_symbol branch: prove_on_breaks is called ----
    prove_result = ActionResult(
        action_id="test.candidate_validate",
        ok=True,
        data={"proof": "ok"},
    )
    prove_mock = AsyncMock(return_value=prove_result)
    with (
        patch(
            "body.atomic.test_actions.PathResolver",
            return_value=MagicMock(tmp_dir=repo_root / "var" / "tmp"),
        ),
        patch("body.atomic.test_actions.prove_on_breaks", new=prove_mock),
        patch(
            "body.atomic.test_actions.ToolRunner.ruff_unfixable_errors",
            return_value="",
        ),
        patch(
            "body.atomic.test_actions.run_tests",
            new=AsyncMock(),
        ),
    ):
        with authorize_execution("test.candidate_validate"):
            res = await action_test_candidate_validate(
                source_file="src/body/mod.py",
                target_path="tests/test_mod.py",
                candidate_content="def test_x():\n    assert True\n",
                core_context=ctx,
                prove_symbol="body.mod.foo",
                new_tests=["tests/test_mod.py::test_x"],
            )
    assert res.ok is True
    assert prove_mock.await_args.kwargs["symbol_name"] == "body.mod.foo"
    assert prove_mock.await_args.kwargs["source_file"] == "src/body/mod.py"
    assert prove_mock.await_args.kwargs["new_tests"] == ["tests/test_mod.py::test_x"]
    assert prove_mock.await_args.kwargs["action_id"] == "test.candidate_validate"
