from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from shared.action_types import ActionImpact, ActionResult


# ID: a393540d-c550-4686-aa44-9619805f0793
async def test_action_assisted_validate_diff(tmp_path):
    # ID: 0aa1ca40-0fde-4002-9754-9668f73991c3
    async def call(**kwargs):
        """Invoke the action while satisfying the governance authorization gate."""
        from body.atomic import assisted_actions as _mod

        with patch("shared.atomic_action.verify_authorization", return_value=None):
            return await _mod.action_assisted_validate_diff(**kwargs)

    # --- early return: missing patch / rules ---------------------------------
    empty_ctx = SimpleNamespace(git_service=None)
    r = await call(patch=None, finding_rules=["R1"], core_context=empty_ctx)
    assert isinstance(r, ActionResult)
    assert r.action_id == "assisted.validate_diff"
    assert r.ok is False
    assert r.impact == ActionImpact.WRITE_DATA
    assert "requires 'patch'" in r.data["error"]

    r = await call(
        patch="diff", finding_rules=[], general=False, core_context=empty_ctx
    )
    assert r.ok is False
    assert "requires 'patch'" in r.data["error"]

    # --- early return: no core_context / no git_service ----------------------
    r = await call(patch="diff", finding_rules=["R1"], core_context=None)
    assert r.ok is False
    assert "core_context" in r.data["error"]

    r = await call(
        patch="diff",
        finding_rules=["R1"],
        core_context=SimpleNamespace(git_service=None),
    )
    assert r.ok is False
    assert (
        r.data["error"]
        == "assisted.validate_diff requires a core_context with git_service"
    )

    # --- worktree + git apply failure ---------------------------------------
    # ID: 10b2fc2a-4111-417c-bf40-359071c1ec3a
    def make_worktree():
        wt = MagicMock()
        wt.repo_path = str(tmp_path / "wt")
        Path(wt.repo_path).mkdir(parents=True, exist_ok=True)
        wt.get_current_commit.return_value = "abc123"
        return wt

    worktree = make_worktree()
    git_service = MagicMock()
    git_service.create_worktree.return_value = worktree
    ctx = SimpleNamespace(git_service=git_service, file_handler=MagicMock())

    applied_fail = SimpleNamespace(returncode=1, stderr="boom")
    applied_ok = SimpleNamespace(returncode=0, stderr="")

    with patch(
        "body.atomic.assisted_actions._apply_to_index", return_value=applied_fail
    ):
        r = await call(patch="diff", finding_rules=["R1"], core_context=ctx)
    assert r.ok is False
    assert r.data["validation_results"] == {"patch_applies": False}
    assert r.data["production_set"] == []
    assert "git apply failed" in r.data["error"]
    worktree.cleanup.assert_called_once()
    git_service.create_worktree.assert_called_with("HEAD")

    # --- graph-dependent engine touch -> refusal ----------------------------
    worktree = make_worktree()
    git_service.create_worktree.return_value = worktree
    with (
        patch("body.atomic.assisted_actions._apply_to_index", return_value=applied_ok),
        patch(
            "body.atomic.assisted_actions._touched_paths",
            return_value=["mind/logic/engines/knowledge_gate.py"],
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.engine_source_files",
            return_value=frozenset({"mind/logic/engines/knowledge_gate.py"}),
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.graph_dependent_engine_files",
            return_value=frozenset({"mind/logic/engines/knowledge_gate.py"}),
        ),
    ):
        r = await call(
            patch="diff",
            finding_rules=["R1"],
            subject_files=["a.py"],
            base_sha="deadbeef",
            core_context=ctx,
        )
    assert r.ok is False
    assert r.data["validation_results"]["not_graph_engine"] is False
    assert r.data["must_refuse_engines"] == ["mind/logic/engines/knowledge_gate.py"]
    assert "graph-dependent audit engine" in r.data["error"]
    git_service.create_worktree.assert_called_with("deadbeef")
    worktree.cleanup.assert_called_once()

    # --- in-process audit normal path (no engine touch), one rule flagged ---
    worktree = make_worktree()
    git_service.create_worktree.return_value = worktree
    finding = {"check_id": "R1", "file_path": "a.py"}
    audit_result = ([finding], set(), {})

    fake_actx = MagicMock()
    fake_actx.load_knowledge_graph = AsyncMock()

    run_tests_result = SimpleNamespace(
        run=True, failures=[], could_not_run=False, isolation=None
    )

    with (
        patch("body.atomic.assisted_actions._apply_to_index", return_value=applied_ok),
        patch("body.atomic.assisted_actions._touched_paths", return_value=["a.py"]),
        patch(
            "mind.logic.engines.registry.EngineRegistry.engine_source_files",
            return_value=frozenset(),
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.graph_dependent_engine_files",
            return_value=frozenset(),
        ),
        patch(
            "body.atomic.assisted_actions.ToolRunner.run_ruff_paths", return_value=True
        ),
        patch("mind.governance.audit_context.AuditorContext", return_value=fake_actx),
        patch(
            "mind.governance.filtered_audit.run_filtered_audit",
            AsyncMock(return_value=audit_result),
        ),
        patch(
            "body.atomic.assisted_actions._run_finding_tests",
            AsyncMock(return_value=run_tests_result),
        ),
        patch("body.atomic.assisted_actions._uncovered_note", return_value="note"),
        patch("body.atomic.assisted_actions._isolation_record", return_value={}),
    ):
        r = await call(
            patch="diff", finding_rules=["R1"], subject_files=["a.py"], core_context=ctx
        )
    assert r.ok is False
    assert r.data["validation_results"]["patch_applies"] is True
    assert r.data["validation_results"]["ruff"] is True
    assert r.data["validation_results"]["audit_rule_cleared:R1"] is False
    assert r.data["validation_results"]["tests"] is True
    assert r.data["production_set"] == ["a.py"]
    assert r.data["finding_rules"] == ["R1"]
    assert r.data["subject_files"] == ["a.py"]
    assert r.data["tests_run"] is True
    assert r.data["tests_note"] == "note"
    assert r.data["tests_not_run_markers"] == "not trio and not integration"
    assert r.data["validated_base_sha"] == "abc123"
    assert len(r.data["patch_sha256"]) == 64
    assert "failure_details" in r.data
    assert "checks_not_run" in r.data
    assert "error" in r.data
    worktree.cleanup.assert_called_once()

    # --- normal passing verdict: rule cleared, no engine touch --------------
    worktree = make_worktree()
    git_service.create_worktree.return_value = worktree
    no_findings = ([], set(), {})
    with (
        patch("body.atomic.assisted_actions._apply_to_index", return_value=applied_ok),
        patch("body.atomic.assisted_actions._touched_paths", return_value=["a.py"]),
        patch(
            "mind.logic.engines.registry.EngineRegistry.engine_source_files",
            return_value=frozenset(),
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.graph_dependent_engine_files",
            return_value=frozenset(),
        ),
        patch(
            "body.atomic.assisted_actions.ToolRunner.run_ruff_paths", return_value=True
        ),
        patch("mind.governance.audit_context.AuditorContext", return_value=fake_actx),
        patch(
            "mind.governance.filtered_audit.run_filtered_audit",
            AsyncMock(return_value=no_findings),
        ),
        patch(
            "body.atomic.assisted_actions._run_finding_tests",
            AsyncMock(return_value=run_tests_result),
        ),
        patch("body.atomic.assisted_actions._uncovered_note", return_value="note"),
        patch("body.atomic.assisted_actions._isolation_record", return_value={}),
    ):
        r = await call(
            patch="diff", finding_rules=["R1"], subject_files=["a.py"], core_context=ctx
        )
    assert r.ok is True
    assert r.data["validation_results"]["audit_rule_cleared:R1"] is True
    assert "failure_details" not in r.data
    assert "error" not in r.data
    worktree.cleanup.assert_called_once()

    # --- subprocess audit path: invalid isolation -> rule not run ------------
    worktree = make_worktree()
    git_service.create_worktree.return_value = worktree
    engine_path = "mind/logic/engines/some_engine.py"
    sandbox_run = SimpleNamespace(isolation="host", repo_path=str(tmp_path))
    with (
        patch("body.atomic.assisted_actions._apply_to_index", return_value=applied_ok),
        patch(
            "body.atomic.assisted_actions._touched_paths", return_value=[engine_path]
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.engine_source_files",
            return_value=frozenset({engine_path}),
        ),
        patch(
            "mind.logic.engines.registry.EngineRegistry.graph_dependent_engine_files",
            return_value=frozenset(),
        ),
        patch(
            "body.atomic.assisted_actions.ToolRunner.run_ruff_paths", return_value=True
        ),
        patch(
            "body.sandbox.repo_audit.run_audit_in_sandbox",
            AsyncMock(return_value=sandbox_run),
        ),
        patch(
            "body.sandbox.repo_audit.isolated_audit",
            return_value=(None, "not isolated"),
        ),
        patch(
            "body.atomic.assisted_actions._run_finding_tests",
            AsyncMock(return_value=run_tests_result),
        ),
        patch("body.atomic.assisted_actions._uncovered_note", return_value="note"),
        patch("body.atomic.assisted_actions._isolation_record", return_value={}),
    ):
        r = await call(
            patch="diff", finding_rules=["R1"], subject_files=["a.py"], core_context=ctx
        )
    assert r.ok is False
    assert r.data["validation_results"]["not_graph_engine"] is True
    assert r.data["validation_results"]["subprocess_audit:R1"] is False
    assert "subprocess_audit:R1" in r.data["checks_not_run"]
    assert r.data["subprocess_error"] == "not isolated"
    worktree.cleanup.assert_called_once()

    # --- general path delegates to _validate_general ------------------------
    worktree = make_worktree()
    git_service.create_worktree.return_value = worktree
    expected = ActionResult(
        action_id="assisted.validate_diff",
        ok=True,
        data={"validation_results": {"patch_applies": True}},
        impact=ActionImpact.WRITE_DATA,
        duration_sec=0.0,
    )
    with (
        patch("body.atomic.assisted_actions._apply_to_index", return_value=applied_ok),
        patch("body.atomic.assisted_actions._touched_paths", return_value=["a.py"]),
        patch(
            "body.atomic.assisted_actions._validate_general",
            AsyncMock(return_value=expected),
        ) as mock_general,
    ):
        r = await call(patch="diff", general=True, core_context=ctx)
    assert r is expected
    mock_general.assert_awaited_once()
    worktree.cleanup.assert_called_once()
