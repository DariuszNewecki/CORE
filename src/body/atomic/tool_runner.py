# src/body/atomic/tool_runner.py

"""Designated subprocess sanctuary for validated-diff tooling (ADR-109, ADR-141).

Provides structural backing for the ``governance.dangerous_execution_primitives``
rule: ``git apply`` and ``ruff check`` are concentrated here as the single
authorised Body sanctuary. Nothing here imports or runs candidate code: pytest
and the stateless audit (which imports the candidate's own engine) run only in
the sandbox (``body.sandbox.repo_tests``, ``body.sandbox.repo_audit``;
external review F1).

All methods operate against a hermetic worktree path supplied by the caller —
never the main working tree.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from shared.infrastructure.git_service import SAFE_GIT_OPTIONS


# The ruff installed beside this interpreter, not one that PATH may lack. ``-P``
# keeps the current directory, the patched worktree, off the import path: a
# ``ruff.py`` in a patch would run here otherwise.
_RUFF = (sys.executable, "-P", "-m", "ruff")


# ID: f8d1f6c2-4218-45eb-aa05-be4869d59da1
class ToolRunner:
    """Subprocess sanctuary for git and ruff invocations."""

    @staticmethod
    # ID: c0aba4ec-ad56-4b7f-b2f1-9235ecfce9a0
    def run_git(
        worktree: Path, *args: str, stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run a git command scoped to *worktree*.

        Git may not look above *worktree* for a repository
        (``GIT_CEILING_DIRECTORIES``): if the worktree has vanished, the
        command fails instead of acting on an enclosing repository — where
        ``git apply`` silently ignores every path outside the current
        directory and reports success.
        """
        env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(worktree).parent)}
        return subprocess.run(
            ["git", *SAFE_GIT_OPTIONS, "-C", str(worktree), *args],
            input=stdin,
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )

    @staticmethod
    # ID: 87732bbe-11c4-42e7-959a-9a786d4ff9c8
    def run_ruff(worktree: Path, files: list[str]) -> bool:
        """Run ``ruff check`` on *files* within *worktree*. Returns True on clean."""
        proc = subprocess.run(
            [*_RUFF, "check", *files],
            cwd=str(worktree),
            text=True,
            capture_output=True,
            check=False,
        )
        return proc.returncode == 0

    @staticmethod
    def _ruff_fix(
        worktree: Path, rel_path: str, content: str
    ) -> subprocess.CompletedProcess[str]:
        """``ruff check --fix`` on stdin as *rel_path*; nothing written."""
        return subprocess.run(
            [
                *_RUFF,
                "check",
                "--fix",
                "--unsafe-fixes",
                "--output-format",
                "concise",
                "--stdin-filename",
                rel_path,
                "-",
            ],
            cwd=str(worktree),
            input=content,
            text=True,
            capture_output=True,
            check=False,
        )

    @staticmethod
    # ID: 4f0c9e2a-7d1b-4c58-a3e6-9b2d5f8e1c47
    def ruff_unfixable_errors(worktree: Path, rel_path: str, content: str) -> str:
        """Lint *content* as if it were *rel_path* in *worktree*, nothing written.

        Errors that ``ruff_fixed`` repairs when the generated test is written
        (import order, unused imports) do not count. Returns ruff's report of
        the errors that remain, or "" when none do — those are the ones CI's
        ``ruff check`` would fail on.
        """
        proc = ToolRunner._ruff_fix(worktree, rel_path, content)
        if proc.returncode == 0:
            return ""
        return proc.stderr.strip() or f"ruff exited {proc.returncode}"

    @staticmethod
    # ID: c1a5e0f7-3b92-4d68-8f14-6e7a9d2b5c03
    def ruff_fixed(worktree: Path, rel_path: str, content: str) -> str:
        """*content* with ruff's lint fixes, for a test CORE has just generated.

        Unsafe fixes delete code, so this is only for a test file a generated
        test is being written to. Returns *content* unchanged when ruff fails.
        """
        proc = ToolRunner._ruff_fix(worktree, rel_path, content)
        return proc.stdout if proc.returncode in (0, 1) and proc.stdout else content

    @staticmethod
    # ID: 2da620be-9bda-496a-904b-34463fbaf6ac
    def run_ruff_paths(worktree: Path, files: list[str]) -> bool:
        """``run_ruff`` limited to *files* that exist in *worktree*.

        A patch's deleted files are in its touched set but no longer on disk;
        ruff would report them as unreadable (E902) and fail the check.
        """
        present = [f for f in files if (worktree / f).is_file()]
        return ToolRunner.run_ruff(worktree, present) if present else True

    @staticmethod
    # ID: 1d964076-348c-4db6-8936-4cefa951228b
    def ruff_report(worktree: Path, files: list[str]) -> str:
        """What ``ruff check`` says about *files*, one line per error, for a
        check that ``run_ruff_paths`` has already failed."""
        present = [f for f in files if (worktree / f).is_file()]
        if not present:
            return ""
        proc = subprocess.run(
            [*_RUFF, "check", "--output-format", "concise", *present],
            cwd=str(worktree),
            text=True,
            capture_output=True,
            check=False,
        )
        return proc.stdout.strip() or proc.stderr.strip()
