from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.fix.atomic_actions import action_fix_atomic_actions
from shared.action_types import ActionResult
from shared.governance_token import authorize_execution


# ID: b845f39d-4d3f-4b1d-b2d4-515c861e45c9
def test_action_fix_atomic_actions(tmp_path, monkeypatch):
    # ------------------------------------------------------------------
    # Build a tiny fake repo layout and a fake CoreContext
    # ------------------------------------------------------------------
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    target_file = repo_root / "pkg" / "mod.py"
    target_file.parent.mkdir(parents=True)
    target_file.write_text("def f():\n    pass\n", encoding="utf-8")

    file_handler = MagicMock()
    core_context = SimpleNamespace(
        git_service=SimpleNamespace(repo_path=repo_root),
        file_handler=file_handler,
    )

    # Fake evaluator result wrapper
    # ID: f23fb758-b599-4417-bf0e-98bd96067ddf
    def make_result_wrapper(violations):
        return SimpleNamespace(data={"violations": violations})

    # ------------------------------------------------------------------
    # 1) Evaluator raises -> ActionResult(ok=False, data={"error": ...})
    # ------------------------------------------------------------------
    bad_evaluator = MagicMock()
    bad_evaluator.execute = AsyncMock(side_effect=RuntimeError("boom"))

    with patch(
        "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
        return_value=bad_evaluator,
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=True)
            )

    assert isinstance(res, ActionResult)
    assert res.action_id == "fix.atomic_actions"
    assert res.ok is False
    assert res.data["error"] == "boom"
    file_handler.write_runtime_text.assert_not_called()

    # ------------------------------------------------------------------
    # 2) No violations -> early return, ok=True, violations_fixed == 0
    # ------------------------------------------------------------------
    empty_evaluator = MagicMock()
    empty_evaluator.execute = AsyncMock(return_value=make_result_wrapper([]))

    with patch(
        "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
        return_value=empty_evaluator,
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=True)
            )

    assert res.action_id == "fix.atomic_actions"
    assert res.ok is True
    assert res.data == {"violations_fixed": 0}
    file_handler.write_runtime_text.assert_not_called()

    # ------------------------------------------------------------------
    # 3) Violations present, fixer modifies source, write=True
    #    -> file written, files_modified=1, violations_fixed=count
    # ------------------------------------------------------------------
    violation_dict = {
        "file": "pkg/mod.py",
        "function": "f",
        "rule": "ATOMIC001",
        "message": "bad atomic action",
        "severity": "error",
        "line": 1,
        "suggested_fix": "do it right",
    }
    viol_evaluator = MagicMock()
    viol_evaluator.execute = AsyncMock(
        return_value=make_result_wrapper([violation_dict])
    )

    modified_source = "def f():\n    return 1\n"

    # ID: ac0298d3-36e8-4fa4-84e6-2e52342fe6bf
    def fake_fix(source, violations, file_path):
        return modified_source

    with (
        patch(
            "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
            return_value=viol_evaluator,
        ),
        patch(
            "body.self_healing.atomic_actions_fixer.fix_file_violations",
            side_effect=fake_fix,
        ),
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=True)
            )

    assert res.action_id == "fix.atomic_actions"
    assert res.ok is True
    assert res.data == {
        "files_modified": 1,
        "violations_fixed": 1,
        "files_failed": 0,
    }
    file_handler.write_runtime_text.assert_called_once_with(
        "pkg/mod.py", modified_source
    )

    # ------------------------------------------------------------------
    # 4) Violations present, fixer modifies source, write=False
    #    -> no write, files_modified=0, violations_fixed=count
    # ------------------------------------------------------------------
    file_handler.reset_mock()
    with (
        patch(
            "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
            return_value=viol_evaluator,
        ),
        patch(
            "body.self_healing.atomic_actions_fixer.fix_file_violations",
            side_effect=fake_fix,
        ),
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=False)
            )

    assert res.ok is True
    assert res.data == {
        "files_modified": 0,
        "violations_fixed": 1,
        "files_failed": 0,
    }
    file_handler.write_runtime_text.assert_not_called()

    # ------------------------------------------------------------------
    # 5) Fixer raises -> files_failed incremented, ok=False
    # ------------------------------------------------------------------
    file_handler.reset_mock()
    with (
        patch(
            "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
            return_value=viol_evaluator,
        ),
        patch(
            "body.self_healing.atomic_actions_fixer.fix_file_violations",
            side_effect=ValueError("cannot fix"),
        ),
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=True)
            )

    assert res.action_id == "fix.atomic_actions"
    assert res.ok is False
    assert res.data["files_failed"] == 1
    assert res.data["files_modified"] == 0
    assert res.data["violations_fixed"] == 0
    file_handler.write_runtime_text.assert_not_called()

    # ------------------------------------------------------------------
    # 6) File missing -> read_text raises -> files_failed incremented, ok=False
    # ------------------------------------------------------------------
    missing_violation = dict(violation_dict)
    missing_violation["file"] = "pkg/missing.py"
    missing_evaluator = MagicMock()
    missing_evaluator.execute = AsyncMock(
        return_value=make_result_wrapper([missing_violation])
    )
    with (
        patch(
            "body.evaluators.atomic_actions_evaluator.AtomicActionsEvaluator",
            return_value=missing_evaluator,
        ),
        patch(
            "body.self_healing.atomic_actions_fixer.fix_file_violations",
            side_effect=fake_fix,
        ),
    ):
        with authorize_execution("fix.atomic_actions"):
            res = asyncio.run(
                action_fix_atomic_actions(core_context=core_context, write=True)
            )

    assert res.ok is False
    assert res.data["files_failed"] == 1
    assert res.data["violations_fixed"] == 0
    assert res.data["files_modified"] == 0
    file_handler.write_runtime_text.assert_not_called()
