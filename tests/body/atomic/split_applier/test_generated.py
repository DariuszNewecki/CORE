from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

from body.atomic.split_applier import action_refactor_apply_split
from shared.governance_token import authorize_execution


# ID: fde95425-a95c-458f-b302-f5d2c170b286
def test_action_refactor_apply_split(tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir(parents=True, exist_ok=True)

    # ID: e693a92c-3dff-4b4a-98a4-3b3d206defff
    def make_context():
        file_handler = MagicMock()
        file_handler.write_runtime_text = MagicMock()
        file_handler.remove_file = MagicMock()
        git_service = MagicMock()
        git_service.repo_path = repo_root
        return SimpleNamespace(file_handler=file_handler, git_service=git_service)

    new_module = repo_root / "pkg" / "sub" / "mod.py"
    new_other = repo_root / "pkg" / "sub" / "other.py"
    monolith = repo_root / "pkg" / "sub" / "monolith.py"

    split_result = SimpleNamespace(
        files=[(new_module, "print('a')"), (new_other, "print('b')")],
        original_path=monolith,
    )

    # ---- write=True: normal path plus skipped entries ----
    ctx = make_context()
    results = [
        {"ok": False, "split_result": split_result},  # skipped: not ok
        {"ok": True, "split_result": None},  # skipped: None split_result
        {"ok": True, "split_result": split_result},  # processed
    ]

    with authorize_execution("refactor.apply_split"):
        out = asyncio.run(action_refactor_apply_split(ctx, results, write=True))

    assert out.action_id == "refactor.apply_split"
    assert out.ok is True
    assert out.data["files_written"] == ["pkg/sub/mod.py", "pkg/sub/other.py"]
    # monolith does not exist yet -> not deleted
    assert out.data["files_deleted"] == []
    assert out.data["files_produced"] == ["pkg/sub/mod.py", "pkg/sub/other.py"]

    assert ctx.file_handler.write_runtime_text.call_count == 2
    ctx.file_handler.write_runtime_text.assert_any_call("pkg/sub/mod.py", "print('a')")
    ctx.file_handler.write_runtime_text.assert_any_call(
        "pkg/sub/other.py", "print('b')"
    )
    ctx.file_handler.remove_file.assert_not_called()

    # ---- write=True with monolith existing: deletion recorded in produced set ----
    ctx2 = make_context()
    monolith.parent.mkdir(parents=True, exist_ok=True)
    monolith.write_text("original", encoding="utf-8")

    try:
        with authorize_execution("refactor.apply_split"):
            out2 = asyncio.run(
                action_refactor_apply_split(
                    ctx2, [{"ok": True, "split_result": split_result}], write=True
                )
            )

        assert out2.ok is True
        assert out2.data["files_deleted"] == ["pkg/sub/monolith.py"]
        assert out2.data["files_written"] == ["pkg/sub/mod.py", "pkg/sub/other.py"]
        assert out2.data["files_produced"] == [
            "pkg/sub/mod.py",
            "pkg/sub/other.py",
            "pkg/sub/monolith.py",
        ]
        ctx2.file_handler.remove_file.assert_called_once_with("pkg/sub/monolith.py")
    finally:
        if monolith.exists():
            monolith.unlink()

    # ---- write=False (dry-run): nothing written, ok always True ----
    ctx3 = make_context()
    with authorize_execution("refactor.apply_split"):
        out3 = asyncio.run(
            action_refactor_apply_split(
                ctx3, [{"ok": True, "split_result": split_result}], write=False
            )
        )

    assert out3.ok is True
    assert out3.data["files_written"] == []
    assert out3.data["files_deleted"] == []
    assert out3.data["files_produced"] == []
    ctx3.file_handler.write_runtime_text.assert_not_called()
    ctx3.file_handler.remove_file.assert_not_called()

    # ---- write=True but no entries processed: ok is False ----
    ctx4 = make_context()
    with authorize_execution("refactor.apply_split"):
        out4 = asyncio.run(
            action_refactor_apply_split(
                ctx4, [{"ok": False, "split_result": split_result}], write=True
            )
        )

    assert out4.ok is False
    assert out4.data["files_written"] == []
    assert out4.data["files_deleted"] == []
    assert out4.data["files_produced"] == []
