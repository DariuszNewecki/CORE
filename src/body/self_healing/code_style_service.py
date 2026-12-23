# src/body/self_healing/code_style_service.py

"""
Provides the service logic for formatting code according to constitutional style rules.

CONSTITUTIONAL FIX: Added 'write' parameter support to respect Dry Run intent.
Ensures that external tools (ruff format) do not mutate the disk unless authorized.
"""

from __future__ import annotations

from pathlib import Path

from shared.utils.subprocess_utils import run_direct_command


# ID: 1655ba02-a26e-4f8b-847a-8e4d16acfea0
def format_code(
    path: str | None = None, write: bool = True, cwd: Path | str | None = None
) -> None:
    """
    Format code using ruff format. Layout only: no statement or comment changes.

    Lint fixes do not belong here. ``ruff check --fix --unsafe-fixes`` deleted
    imports, assignments and comments in files CORE was asked only to format.

    Args:
        path: Optional specific target. Defaults to src and tests.
        write: If False, runs in check-only mode (Dry Run).
        cwd: Optional working directory for the ruff subprocess. Fix actions
            running inside a hermetic flow worktree (ADR-106) pass the scoped
            repo_path so ruff formats the sandbox tree rather than the real
            one (#638); None runs in the process cwd (CLI default).
    """
    if path is None:
        targets = ["src", "tests"]
    else:
        targets = [path]

    # --- Ruff Format Configuration ---
    ruff_format_args = ["format"]
    if not write:
        ruff_format_args.append("--check")
    ruff_format_args.extend(targets)

    # #660: ruff exits 1 to report files it would reformat and reserves 2 for a
    # genuine tool error, so (0, 1) count as success. Ruff is launched directly:
    # `poetry run` needs a pyproject.toml, which a governed target need not
    # have, and its own failure also exits 1 (ADR-159 Notes).
    run_direct_command(
        f"✨ Ruff Format ({'Write' if write else 'Check'}): {' '.join(targets)}",
        "ruff",
        ruff_format_args,
        cwd=cwd,
        allowed_returncodes=(0, 1),
    )
