from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from body.atomic.build_test_for_symbol_action import action_build_test_for_symbol
from shared.governance_token import authorize_execution


# ID: 6a812ae5-1748-4b51-8ee3-c3c87cec27ae
def test_action_build_test_for_symbol(tmp_path):
    repo_root = tmp_path
    source_rel = "src/body/foo.py"
    source_path = repo_root / source_rel
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text("def foo():\n    return 1\n", encoding="utf-8")

    test_rel = "tests/body/test_foo.py"
    test_path = repo_root / test_rel
    test_path.parent.mkdir(parents=True, exist_ok=True)

    class _Ctx:
        pass

    # ID: f126b764-5b95-4f76-a222-db0596b3bab2
    def make_ctx():
        ctx = _Ctx()
        git = MagicMock()
        git.repo_path = repo_root
        ctx.git_service = git
        ctx.file_handler = MagicMock()
        ctx.file_handler.write = MagicMock()
        return ctx

    valid_validation = MagicMock()
    valid_validation.is_valid = True
    valid_validation.violations = []

    invalid_validation = MagicMock()
    invalid_validation.is_valid = False
    v1 = MagicMock()
    v1.rule_name = "r1"
    v1.message = "bad"
    v1.severity = "error"
    invalid_validation.violations = [v1]

    guard = MagicMock()
    guard.validate_generated_code = MagicMock(return_value=valid_validation)

    snippet = (
        "from __future__ import annotations\n\ndef test_foo():\n    assert foo() == 1\n"
    )
    stripped = "def test_foo():\n    assert foo() == 1\n"

    with authorize_execution("build.test_for_symbol"):
        # 1. source_to_test_path raises ValueError
        with patch(
            "body.atomic.build_test_for_symbol_action.source_to_test_path",
            side_effect=ValueError("cannot map"),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=make_ctx(),
                    write=False,
                )
            )
            assert res.action_id == "build.test_for_symbol"
            assert res.ok is False
            assert "Cannot derive test path" in res.data["error"]
            assert "cannot map" in res.data["error"]

        # 2. source file does not exist
        with patch(
            "body.atomic.build_test_for_symbol_action.source_to_test_path",
            return_value=test_rel,
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file="src/body/missing.py",
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=make_ctx(),
                    write=False,
                )
            )
            assert res.ok is False
            assert "Source file not found" in res.data["error"]
            assert "src/body/missing.py" in res.data["error"]

        # 3. IntentGuard raises
        guard_raise = MagicMock()
        guard_raise.validate_generated_code = MagicMock(
            side_effect=RuntimeError("boom")
        )
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard_raise,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=make_ctx(),
                    write=False,
                )
            )
            assert res.ok is False
            assert "IntentGuard raised" in res.data["error"]
            assert "boom" in res.data["error"]
            assert res.data["test_file"] == test_rel

        # 4. IntentGuard reports violations
        guard_invalid = MagicMock()
        guard_invalid.validate_generated_code = MagicMock(
            return_value=invalid_validation
        )
        ctx = make_ctx()
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard_invalid,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=ctx,
                    write=True,
                )
            )
            assert res.ok is False
            assert res.data["error"] == "intent_guard_violations"
            assert res.data["violations"] == [
                {"rule_name": "r1", "message": "bad", "severity": "error"}
            ]
            assert res.data["test_file"] == test_rel
            assert res.data["symbol_name"] == "foo"
            ctx.file_handler.write.assert_not_called()

        # 5. Happy path, no write
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=make_ctx(),
                    write=False,
                )
            )
            assert res.action_id == "build.test_for_symbol"
            assert res.ok is True
            assert res.data["source_file"] == source_rel
            assert res.data["symbol_name"] == "foo"
            assert res.data["symbol_kind"] == "function"
            assert res.data["test_file"] == test_rel
            assert res.data["write"] is False
            assert res.data["files_produced"] == []

        # 6. Happy path, write=True on fresh file -> adds future import + __init__.py chain
        ctx = make_ctx()
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.strip_leading_future_imports",
                return_value=stripped,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.ToolRunner.ruff_fixed",
                side_effect=lambda root, rel, content: content,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=ctx,
                    write=True,
                )
            )
            assert res.ok is True
            assert res.data["write"] is True
            assert res.data["files_produced"][0] == test_rel
            written_test = ctx.file_handler.write.call_args_list[0]
            assert written_test.args[0] == test_rel
            assert written_test.args[1].startswith(
                "from __future__ import annotations\n\n\n"
            )
            assert "def test_foo():" in written_test.args[1]
            # __init__.py files created for tests dir chain
            init_paths = [c.args[0] for c in ctx.file_handler.write.call_args_list[1:]]
            assert "tests/body/__init__.py" in init_paths
            assert "tests/__init__.py" in init_paths

        # 7. Write refusal on colliding test name
        test_path.write_text("def test_foo():\n    assert True\n", encoding="utf-8")
        ctx = make_ctx()
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.strip_leading_future_imports",
                return_value=stripped,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action._colliding_test_names",
                return_value=["test_foo"],
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.ToolRunner.ruff_fixed",
                side_effect=lambda root, rel, content: content,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=ctx,
                    write=True,
                )
            )
            assert res.ok is False
            assert res.data["error"] == "test_name_collision"
            assert res.data["colliding_names"] == ["test_foo"]
            assert res.data["test_file"] == test_rel
            ctx.file_handler.write.assert_not_called()

        # 8. File write failure
        test_path.unlink()
        ctx = make_ctx()
        ctx.file_handler.write.side_effect = OSError("disk full")
        with (
            patch(
                "body.atomic.build_test_for_symbol_action.source_to_test_path",
                return_value=test_rel,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.get_intent_guard",
                return_value=guard,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.strip_leading_future_imports",
                return_value=stripped,
            ),
            patch(
                "body.atomic.build_test_for_symbol_action.ToolRunner.ruff_fixed",
                side_effect=lambda root, rel, content: content,
            ),
        ):
            res = asyncio.run(
                action_build_test_for_symbol(
                    source_file=source_rel,
                    symbol_name="foo",
                    symbol_kind="function",
                    generated_code=snippet,
                    core_context=ctx,
                    write=True,
                )
            )
            assert res.ok is False
            assert "File write failed" in res.data["error"]
            assert "disk full" in res.data["error"]
            assert res.data["test_file"] == test_rel
