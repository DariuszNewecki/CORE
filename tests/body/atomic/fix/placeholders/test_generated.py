from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from body.atomic.fix.placeholders import action_fix_placeholders


# ID: 28355763-9dc5-4896-a0d0-f85282942207
def test_action_fix_placeholders(tmp_path):
    # Create a src directory with two python files
    src = tmp_path / "src"
    src.mkdir()
    py1 = src / "a.py"
    py1.write_text("# placeholder content\n")
    py2 = src / "b.py"
    py2.write_text("# already fixed content\n")

    def _ctx() -> MagicMock:
        ctx = MagicMock()
        ctx.git_service.repo_path = tmp_path
        ctx.file_handler = MagicMock()
        return ctx

    auth_patch = patch(
        "shared.atomic_action.verify_authorization", lambda *a, **k: None
    )
    with auth_patch:
        # ---- Targeted mode: outside src scope ----------------------------
        ctx = _ctx()
        outside = tmp_path / "outside.py"
        outside.write_text("x = 1\n")
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ) as fixer:
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="outside.py")
            )
        assert result.ok is False
        assert result.action_id == "fix.placeholders"
        assert "outside src" in result.data["error"].lower()
        assert result.data["file_path"] == "outside.py"
        fixer.assert_not_called()
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Targeted mode: not a .py file -------------------------------
        txt = src / "notes.txt"
        txt.write_text("hello\n")
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ) as fixer:
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="src/notes.txt")
            )
        assert result.ok is False
        assert "not a .py file" in result.data["error"]
        assert result.data["file_path"] == "src/notes.txt"
        fixer.assert_not_called()
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Targeted mode: no placeholders found ------------------------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c,
        ) as fixer:
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="src/b.py")
            )
        assert result.ok is True
        assert result.data["files_affected"] == 0
        assert result.data["written"] is False
        assert result.data["file_path"] == "src/b.py"
        assert result.data["note"] == "no placeholders found"
        fixer.assert_called_once_with("# already fixed content\n")
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Targeted mode: placeholders found, write=False --------------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ):
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="src/a.py")
            )
        assert result.ok is True
        assert result.data["files_affected"] == 1
        assert result.data["written"] is False
        assert result.data["file_path"] == "src/a.py"
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Targeted mode: placeholders found, write=True ---------------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ):
            result = asyncio.run(
                action_fix_placeholders(ctx, write=True, file_path="src/a.py")
            )
        assert result.ok is True
        assert result.data["files_affected"] == 1
        assert result.data["written"] is True
        assert result.data["file_path"] == "src/a.py"
        ctx.file_handler.write_runtime_text.assert_called_once_with(
            "src/a.py", "# FIXED content\n"
        )

        # ---- Targeted mode: exception in fixer -> _error_data ------------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=RuntimeError("boom"),
        ):
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="src/a.py")
            )
        assert result.ok is False
        assert "error" in result.data
        assert "boom" in str(result.data["error"])
        assert result.data.get("file_path") == "src/a.py"
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Targeted mode: missing file -> not a .py file branch --------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c,
        ) as fixer:
            result = asyncio.run(
                action_fix_placeholders(ctx, write=False, file_path="src/missing.py")
            )
        assert result.ok is False
        assert "not a .py file" in result.data["error"]
        assert fixer.assert_not_called() is None
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Sweep mode: no file_path, write=True ------------------------
        py1.write_text("# placeholder content\n")
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ):
            result = asyncio.run(action_fix_placeholders(ctx, write=True))
        assert result.ok is True
        assert result.data["mode"] == "sweep"
        assert result.data["written"] is True
        assert result.data["files_affected"] == 1
        ctx.file_handler.write_runtime_text.assert_called_once_with(
            "src/a.py", "# FIXED content\n"
        )

        # ---- Sweep mode: write=False, nothing written --------------------
        py1.write_text("# placeholder content\n")
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=lambda c: c.replace("placeholder", "FIXED"),
        ):
            result = asyncio.run(action_fix_placeholders(ctx, write=False))
        assert result.ok is True
        assert result.data["mode"] == "sweep"
        assert result.data["written"] is False
        assert result.data["files_affected"] == 1
        ctx.file_handler.write_runtime_text.assert_not_called()

        # ---- Sweep mode: exception propagation ---------------------------
        ctx = _ctx()
        with patch(
            "body.self_healing.placeholder_fixer_service.fix_placeholders_in_content",
            side_effect=ValueError("sweep boom"),
        ):
            result = asyncio.run(action_fix_placeholders(ctx, write=True))
        assert result.ok is False
        assert "error" in result.data
        assert "sweep boom" in str(result.data["error"])
        assert result.data.get("mode") == "sweep"
