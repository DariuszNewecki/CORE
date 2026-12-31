# src/body/services/draft_patch_service.py
"""One patch from the files an author drafted (#1728).

The drafts are written into a throwaway worktree at the base commit, shaped as
every file CORE writes (``# ID:`` lines, black, import order) and without the
imports they do not use, and read back as one unified diff. The checkout itself
is never touched.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from body.atomic.tool_runner import ToolRunner
from body.infrastructure.storage.file_handler import FileHandler
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.utils.subprocess_utils import run_command_async


if TYPE_CHECKING:
    from shared.infrastructure.git_service import GitService

logger = getLogger(__name__)

_CFG = load_operational_config().workers.violation_remediator


# ID: b4ed3a71-423d-422c-99ae-37bc845a5dbe
async def build_draft_patch(
    git_service: GitService, files: dict[str, str], base_sha: str
) -> str:
    """The unified diff from *base_sha* to *files* (repo-relative path to
    complete content); ``""`` when they change nothing.

    Raises ValueError for a file that is not valid Python, the write guard's
    refusal for a path CORE may not write, RuntimeError when git fails.
    """
    worktree = git_service.create_worktree(base_sha)
    try:
        root = Path(worktree.repo_path)
        handler = FileHandler(str(root))
        for path, content in files.items():
            handler.write(path, content)
            if path.endswith(".py"):
                await align_python_file(root / path, drop_unused_imports=True)
        for command in (
            ("add", "--", *files),
            ("diff", "--cached", "--no-color", "--no-ext-diff"),
        ):
            result = ToolRunner.run_git(root, *command)
            if result.returncode != 0:
                raise RuntimeError(
                    f"git {command[0]} failed: {result.stderr.strip()[:300]}"
                )
        return result.stdout
    finally:
        worktree.cleanup()


def _ruff_fix(rule: str, path: Path) -> list[str]:
    """ruff's own safe fix for one rule."""
    ruff = [sys.executable, "-m", "ruff", "check", "--select", rule, "--fix"]
    return [*ruff, str(path)]


# ID: a7d75f53-490d-4df3-92f1-075b8615c4c9
async def align_python_file(path: Path, *, drop_unused_imports: bool = False) -> None:
    """Best effort: black and import order on *path*. A failure is logged,
    never raised; the checks that follow find what remains.

    *drop_unused_imports* first takes out what ruff's F401 finds and can fix
    safely; ``# noqa`` and the project's own ruff settings count (#1743)."""
    unused = ("ruff-unused-imports", _ruff_fix("F401", path))
    for label, cmd in (
        *([unused] if drop_unused_imports else []),
        # The running interpreter's own tools: the release runtime has no
        # Poetry, and its venv is not necessarily first on PATH.
        ("black", [sys.executable, "-m", "black", str(path)]),
        ("ruff-isort", _ruff_fix("I", path)),
    ):
        try:
            proc = await asyncio.wait_for(
                run_command_async(cmd), timeout=_CFG.ceremony_timeout_sec
            )
        except Exception as exc:
            logger.warning("%s failed for %s: %s", label, path, exc)
            continue
        if proc.returncode != 0:
            logger.warning(
                "%s returned %d for %s: %s",
                label,
                proc.returncode,
                path,
                (proc.stderr or "")[:300],
            )
