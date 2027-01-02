from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.build_tests_action import action_build_tests
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


class _FakeAgent:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.generate_or_repair = AsyncMock(
            return_value="from __future__ import annotations\n\ndef test_x():\n    assert True\n"
        )


# ID: 9159a897-a0ce-4759-9e75-4ae84b68048a
def test_action_build_tests(tmp_path):
    repo_root = tmp_path
    src = repo_root / "src" / "foo" / "bar.py"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("def bar():\n    return 1\n", encoding="utf-8")

    # ---- shared context/registry doubles ----
    registry = MagicMock()
    registry.session = MagicMock(name="session")
    registry.get_cognitive_service = AsyncMock(return_value=MagicMock(name="cog"))
    registry.get_auditor_context = AsyncMock(return_value=MagicMock(name="aud"))

    git_service = SimpleNamespace(repo_path=repo_root)

    cognitive_service = MagicMock(name="cognitive_service")
    auditor_context = MagicMock(name="auditor_context")

    ctx = SimpleNamespace(
        registry=registry,
        git_service=git_service,
        cognitive_service=None,
        auditor_context=None,
        action_executor=None,
        context_service=None,
    )

    # ---- doubles for dependencies imported INSIDE the function ----
    fake_prompt_pipeline_cls = MagicMock(name="PromptPipeline")
    fake_coder_agent_cls = _FakeAgent
    fake_executor_cls = MagicMock(name="ActionExecutor")

    def _import_class(path):
        if path.endswith("PromptPipeline"):
            return fake_prompt_pipeline_cls
        if path.endswith("CoderAgent"):
            return fake_coder_agent_cls
        if path.endswith("ContextService"):
            return MagicMock(name="ContextService")
        raise AssertionError(f"unexpected import_class: {path}")

    fake_guard = MagicMock(name="IntentGuard")
    fake_create_file = AsyncMock(
        return_value=ActionResult(
            action_id="create.file", ok=True, data={}, duration_sec=0.0
        )
    )

    with (
        patch("body.atomic.executor.ActionExecutor", fake_executor_cls),
        patch("body.atomic.file_ops.action_create_file", fake_create_file),
        patch("body.governance.intent_guard.get_intent_guard", return_value=fake_guard),
        patch(
            "body.services.service_registry._ServiceLoader.import_class",
            side_effect=_import_class,
        ),
        patch(
            "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
            return_value="tests/foo/bar/test_generated.py",
        ) as mock_s2t,
    ):
        # ==================== 1) normal case (write=False) ====================
        with authorize_execution("build.tests"):
            result = asyncio.run(action_build_tests("src/foo/bar.py", ctx, write=False))

        assert isinstance(result, ActionResult)
        assert result.ok is True, result
        assert result.action_id == "build.tests"
        assert result.data["source_file"] == "src/foo/bar.py"
        assert result.data["test_file"] == "tests/foo/bar/test_generated.py"
        assert result.data["write"] is False
        assert result.data["files_produced"] == []

        assert registry.get_cognitive_service.await_count >= 1
        assert registry.get_auditor_context.await_count >= 1
        assert fake_create_file.await_count == 0

        # ==================== 2) normal case (write=True) ====================
        ctx2 = SimpleNamespace(
            registry=registry,
            git_service=git_service,
            cognitive_service=cognitive_service,
            auditor_context=auditor_context,
            action_executor=MagicMock(name="executor"),
            context_service=MagicMock(name="ctx_svc"),
        )
        with authorize_execution("build.tests"):
            result_w = asyncio.run(
                action_build_tests("src/foo/bar.py", ctx2, write=True)
            )

        assert result_w.ok is True, result_w
        assert result_w.data["write"] is True
        assert result_w.data["files_produced"] == ["tests/foo/bar/test_generated.py"]
        assert fake_create_file.await_count == 1
        args, kwargs = fake_create_file.await_args
        assert args[0] == "tests/foo/bar/test_generated.py"
        assert args[2] is ctx2
        assert kwargs["write"] is True

        # ==================== 3) invalid source path ====================
        with patch(
            "shared.infrastructure.intent.test_coverage_paths.source_to_test_path",
            side_effect=ValueError("bad path"),
        ):
            with authorize_execution("build.tests"):
                bad = asyncio.run(
                    action_build_tests("src/foo/bar.py", ctx, write=False)
                )
        assert bad.ok is False, bad
        assert bad.action_id == "build.tests"
        assert "Invalid source path" in bad.data["error"]
        assert "bad path" in bad.data["error"]

        # ==================== 4) missing source file ====================
        mock_s2t.return_value = "tests/missing/test_generated.py"
        with authorize_execution("build.tests"):
            missing = asyncio.run(
                action_build_tests("src/missing.py", ctx, write=False)
            )
        assert missing.ok is False, missing
        assert "Source file not found" in missing.data["error"]
        assert "src/missing.py" in missing.data["error"]

        # ==================== 5) CoderAgent init failure ====================
        def _boom_import(path):
            if path.endswith("CoderAgent"):
                raise RuntimeError("init boom")
            return _import_class(path)

        with patch(
            "body.services.service_registry._ServiceLoader.import_class",
            side_effect=_boom_import,
        ):
            with authorize_execution("build.tests"):
                init_fail = asyncio.run(
                    action_build_tests("src/foo/bar.py", ctx, write=False)
                )
        assert init_fail.ok is False, init_fail
        assert "CoderAgent initialization failed" in init_fail.data["error"]
        assert "init boom" in init_fail.data["error"]

        # ==================== 6) generate_or_repair raises ====================
        class _RaisingAgent:
            def __init__(self, **kwargs):
                self.generate_or_repair = AsyncMock(
                    side_effect=RuntimeError("gen boom")
                )

        def _import_raising(path):
            if path.endswith("CoderAgent"):
                return _RaisingAgent
            return _import_class(path)

        with patch(
            "body.services.service_registry._ServiceLoader.import_class",
            side_effect=_import_raising,
        ):
            with authorize_execution("build.tests"):
                gen_fail = asyncio.run(
                    action_build_tests("src/foo/bar.py", ctx, write=False)
                )
        assert gen_fail.ok is False, gen_fail
        assert "Code generation failed" in gen_fail.data["error"]
        assert "gen boom" in gen_fail.data["error"]
        assert gen_fail.data["test_file"] == "tests/missing/test_generated.py"

        # ==================== 7) empty code returned ====================
        class _EmptyAgent:
            def __init__(self, **kwargs):
                self.generate_or_repair = AsyncMock(return_value="   \n  ")

        def _import_empty(path):
            if path.endswith("CoderAgent"):
                return _EmptyAgent
            return _import_class(path)

        with patch(
            "body.services.service_registry._ServiceLoader.import_class",
            side_effect=_import_empty,
        ):
            with authorize_execution("build.tests"):
                empty = asyncio.run(
                    action_build_tests("src/foo/bar.py", ctx, write=False)
                )
        assert empty.ok is False, empty
        assert "CoderAgent returned empty code" in empty.data["error"]
        assert empty.data["test_file"] == "tests/missing/test_generated.py"

        # ==================== 8) IntentGuard validation failure ====================
        guard_fail_result = ActionResult(
            action_id="build.tests",
            ok=False,
            data={"error": "IntentGuard rejected"},
            duration_sec=0.0,
        )
        with patch(
            "body.atomic.build_tests_action._run_intent_guard_check",
            return_value=guard_fail_result,
        ):
            with authorize_execution("build.tests"):
                guard_fail = asyncio.run(
                    action_build_tests("src/foo/bar.py", ctx, write=False)
                )
        assert guard_fail.ok is False, guard_fail
        assert guard_fail.data["error"] == "IntentGuard rejected"

        # ==================== 9) action_create_file returns not ok ====================
        fake_create_file.return_value = ActionResult(
            action_id="create.file",
            ok=False,
            data={"error": "syntax error"},
            duration_sec=0.0,
        )
        with authorize_execution("build.tests"):
            write_fail = asyncio.run(
                action_build_tests("src/foo/bar.py", ctx2, write=True)
            )
        assert write_fail.ok is False, write_fail
        assert write_fail.data["error"] == "Failed to write test file"
        assert write_fail.data["details"] == {"error": "syntax error"}
        assert write_fail.data["test_file"] == "tests/missing/test_generated.py"

        # ==================== 10) action_create_file raises ====================
        fake_create_file.side_effect = OSError("disk full")
        with authorize_execution("build.tests"):
            write_exc = asyncio.run(
                action_build_tests("src/foo/bar.py", ctx2, write=True)
            )
        assert write_exc.ok is False, write_exc
        assert "File write failed" in write_exc.data["error"]
        assert "disk full" in write_exc.data["error"]
        assert write_exc.data["test_file"] == "tests/missing/test_generated.py"
