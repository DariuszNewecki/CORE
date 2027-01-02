from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.modularity_fix import action_fix_modularity
from shared.governance_token import authorize_execution


def _make_ctx(repo_root: Path):
    core_context = MagicMock()
    core_context.git_service.repo_path = repo_root
    core_context.file_handler = MagicMock()
    return core_context


def _make_plan(modules=2):
    plan = MagicMock()
    plan.modules = [MagicMock() for _ in range(modules)]
    plan.source_file = ""
    plan.new_package_name = ""
    plan.validate = MagicMock()
    return plan


def _make_verdict(ok=True, ratio=0.95):
    verdict = MagicMock()
    verdict.ok = ok
    verdict.data = {"ratio": ratio}
    return verdict


@pytest.mark.asyncio
# ID: 5bb97b87-fbc2-4b9d-85dd-f4a3643c8d40
async def test_action_fix_modularity(tmp_path, monkeypatch):
    import body.atomic.modularity_fix as mod
    from body.atomic.split_plan import SplitPlan, SplitPlanError

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    rel_path = "pkg/mod.py"
    target = repo_root / rel_path
    target.parent.mkdir(parents=True)
    target.write_text("def f():\n    return 1\n", encoding="utf-8")

    ctx = _make_ctx(repo_root)

    # --- Failure: file not found ---
    with authorize_execution("fix.modularity"):
        res = await action_fix_modularity(ctx, "missing.py", "{}")
    assert res.ok is False
    assert "File not found" in res.data["error"]

    # --- Failure: plan parse error ---
    with patch.object(
        SplitPlan, "from_llm_json", side_effect=SplitPlanError("bad json")
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "not-json")
    assert res.ok is False
    assert "plan validation failed" in res.data["error"]
    assert res.data["file"] == rel_path

    # --- Failure: re-validation error (after structural overrides) ---
    plan = _make_plan()
    with patch.object(SplitPlan, "from_llm_json", return_value=plan):
        plan.validate.side_effect = SplitPlanError("nope")
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert "plan re-validation failed" in res.data["error"]
    assert plan.source_file == rel_path
    assert plan.new_package_name == target.stem

    # --- Failure: splitter raises SplitPlanError ---
    plan = _make_plan()
    fake_splitter = MagicMock()
    fake_splitter.split.side_effect = SplitPlanError("boom")
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert "split failed" in res.data["error"]

    # --- Failure: split produced no files ---
    plan = _make_plan()
    empty_result = MagicMock()
    empty_result.files = []
    fake_splitter = MagicMock()
    fake_splitter.split.return_value = empty_result
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert res.data["error"] == "split produced no files"

    # --- Failure: decorator conservation gate ---
    plan = _make_plan()
    pkg_init = repo_root / "pkg" / "__init__.py"
    pkg_main = repo_root / "pkg" / "main.py"
    split_result = MagicMock()
    split_result.files = [
        (pkg_init, "x = 1\n"),
        (pkg_main, "y = 2\n"),
    ]
    fake_splitter = MagicMock()
    fake_splitter.split.return_value = split_result
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
        patch.object(
            mod,
            "_check_decorator_conservation",
            return_value=["@register_action"],
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert res.data["error"] == "decorator_loss_detected"
    assert res.data["missing_decorators"] == ["@register_action"]

    # --- Failure: conservation validator raises ---
    plan = _make_plan()
    fake_validator = MagicMock()
    fake_validator.evaluate = AsyncMock(side_effect=RuntimeError("validator blew up"))
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
        patch.object(mod, "_check_decorator_conservation", return_value=[]),
        patch(
            "body.validators.logic_conservation_validator.LogicConservationValidator",
            return_value=fake_validator,
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert "conservation gate error" in res.data["error"]

    # --- Failure: logic evaporation ---
    plan = _make_plan()
    fake_validator = MagicMock()
    fake_validator.evaluate = AsyncMock(return_value=_make_verdict(ok=False, ratio=0.2))
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
        patch.object(mod, "_check_decorator_conservation", return_value=[]),
        patch(
            "body.validators.logic_conservation_validator.LogicConservationValidator",
            return_value=fake_validator,
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}")
    assert res.ok is False
    assert res.data["error"] == "logic_evaporation"
    assert res.data["ratio"] == 0.2

    # --- Success: dry run (write=False) ---
    plan = _make_plan(modules=2)
    fake_validator = MagicMock()
    fake_validator.evaluate = AsyncMock(return_value=_make_verdict(ok=True, ratio=0.9))
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
        patch.object(mod, "_check_decorator_conservation", return_value=[]),
        patch(
            "body.validators.logic_conservation_validator.LogicConservationValidator",
            return_value=fake_validator,
        ),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}", write=False)
    assert res.ok is True
    assert res.data["action"] == "split"
    assert res.data["file"] == rel_path
    assert res.data["modules"] == 2
    assert res.data["files_count"] == 2
    assert res.data["files_produced"] == [
        "pkg/__init__.py",
        "pkg/main.py",
    ]
    assert res.data["write"] is False
    assert res.data["would_delete"] == rel_path
    assert "deleted_original" not in res.data
    ctx.file_handler.write_runtime_text.assert_not_called()
    ctx.file_handler.remove_file.assert_not_called()

    # --- Success: write=True ---
    plan = _make_plan(modules=2)
    fake_validator = MagicMock()
    fake_validator.evaluate = AsyncMock(return_value=_make_verdict(ok=True, ratio=0.9))
    invalidated = repo_root / "pkg" / "__pycache__" / "old.pyc"
    with (
        patch.object(SplitPlan, "from_llm_json", return_value=plan),
        patch(
            "body.atomic.modularity_splitter.ModularitySplitter",
            return_value=fake_splitter,
        ),
        patch.object(mod, "_check_decorator_conservation", return_value=[]),
        patch(
            "body.validators.logic_conservation_validator.LogicConservationValidator",
            return_value=fake_validator,
        ),
        patch.object(mod, "_invalidate_split_pycache", return_value=[invalidated]),
    ):
        with authorize_execution("fix.modularity"):
            res = await action_fix_modularity(ctx, rel_path, "{}", write=True)
    assert res.ok is True
    assert res.data["write"] is True
    assert res.data["deleted_original"] == rel_path
    assert "would_delete" not in res.data
    assert ctx.file_handler.write_runtime_text.call_count == 2
    ctx.file_handler.write_runtime_text.assert_any_call("pkg/__init__.py", "x = 1\n")
    ctx.file_handler.write_runtime_text.assert_any_call("pkg/main.py", "y = 2\n")
    ctx.file_handler.remove_file.assert_called_once_with(rel_path)
