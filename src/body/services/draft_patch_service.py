# src/body/services/draft_patch_service.py
"""One patch from the files an author drafted (#1728).

The drafts are written into a throwaway worktree at the base commit, shaped as
every file CORE writes (``# ID:`` lines, black, import order), with ruff's own
safe fixes, and read back as one unified diff. The checkout itself is never
touched.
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
        await _write_drafts(root, files)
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


# ID: 5815c807-12ec-49e4-a92a-dc594f888301
async def shape_and_lint(
    git_service: GitService, path: str, content: str, base_sha: str
) -> tuple[str, str]:
    """The Python file *path* as ``build_draft_patch`` would put it in the patch,
    and what ruff still finds in it, asked as the check of the finished patch
    asks it; ``""`` when it finds nothing.

    Raises what ``build_draft_patch`` raises for a file it cannot write, and
    RuntimeError when ruff could not judge the file.
    """
    worktree = git_service.create_worktree(base_sha)
    try:
        root = Path(worktree.repo_path)
        await _write_drafts(root, {path: content})
        shaped = (root / path).read_text(encoding="utf-8")
        if ToolRunner.run_ruff_paths(root, [path]):
            return shaped, ""
        report = ToolRunner.ruff_report(root, [path])
        # A finding names the file. Anything else is ruff's own failure, such as
        # settings it cannot read.
        if not any(line.startswith(f"{path}:") for line in report.splitlines()):
            raise RuntimeError(
                f"ruff could not run: {report[:300] or 'it said nothing'}"
            )
        return shaped, report
    finally:
        worktree.cleanup()


async def _write_drafts(root: Path, files: dict[str, str]) -> None:
    """Write *files* under *root* in the shape CORE gives every file."""
    handler = FileHandler(str(root))
    for path, content in files.items():
        handler.write(path, content)
        if path.endswith(".py"):
            await align_python_file(root / path, fix_what_is_safe=True)


# ID: a7d75f53-490d-4df3-92f1-075b8615c4c9
async def align_python_file(path: Path, *, fix_what_is_safe: bool = False) -> None:
    """Best effort: black and import order on *path*. A failure is logged,
    never raised; the checks that follow find what remains.

    *fix_what_is_safe* first applies every fix that ruff itself calls safe, for
    the rules the project selects, and never an unsafe one (#1747)."""
    ruff = [sys.executable, "-m", "ruff", "check", "--fix"]
    # What ruff cannot fix is no failure of this step: --exit-zero.
    safe = [*ruff, "--no-unsafe-fixes", "--exit-zero", str(path)]
    for label, cmd in (
        *([("ruff-safe-fixes", safe)] if fix_what_is_safe else []),
        # The running interpreter's own tools: the release runtime has no
        # Poetry, and its venv is not necessarily first on PATH.
        ("black", [sys.executable, "-m", "black", str(path)]),
        ("ruff-isort", [*ruff, "--select", "I", str(path)]),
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
