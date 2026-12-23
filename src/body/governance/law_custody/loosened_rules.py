# src/body/governance/law_custody/loosened_rules.py
"""
Which rules a change loosens (#1640): ``code audit --offline --base <ref>``.

Compares ``.intent/`` as committed at *base* with the ``.intent/`` on disk,
the one the audit evaluates, and keeps the D5 warnings (``law_warnings``) that
mark a weakening. Information for a person: it is no finding and never part of
the verdict.

The result always says which of three things is true: rules were loosened (each
is listed), none were, or the two could not be compared (and why). "Not
compared" is never presented as "none".

CONSTITUTIONAL ALIGNMENT:
- Read-only: git is read through GitService, nothing is written or fetched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from body.governance.law_custody.law_warnings import (
    compute_warnings,
    judged,
    readable,
)
from shared.infrastructure.git_service import GitService
from shared.logger import getLogger


logger = getLogger(__name__)


# ID: 2a94c7d1-58be-4e06-9f3a-7bd0165ce8f2
def not_compared(base: str, reason: str) -> dict[str, Any]:
    """The result when the comparison could not be made."""
    return {
        "base": base,
        "base_commit": None,
        "compared": False,
        "reason": reason,
        "rules": [],
    }


# ID: 91e6b03f-d72c-4a58-8c1e-f4a90b7d3e65
def loosened_rules(repo_path: Path, base: str) -> dict[str, Any]:
    """The rules loosened between *base* and the ``.intent/`` in *repo_path*.

    Never raises: whatever goes wrong here must not change the audit it
    accompanies, so it becomes a "not compared" with its reason."""
    try:
        return _compare(Path(repo_path).resolve() / ".intent", base)
    except Exception as exc:
        logger.warning("rules not compared with %s: %s", base, exc)
        return not_compared(base, f"the comparison failed: {exc}")


def _compare(intent_root: Path, base: str) -> dict[str, Any]:
    top = GitService.toplevel_of(intent_root)
    if top is None:
        return not_compared(base, "this is not a git repository")
    git = GitService(top)
    commit = git.resolve_commit(base)
    if commit is None:
        return not_compared(
            base,
            f"this checkout does not hold {base} "
            "(a checkout of one commit has only that commit; fetch the base first)",
        )
    # A repository audited in a subdirectory keeps its law there; the warnings
    # know the paths from .intent/ on.
    root = intent_root.relative_to(top).as_posix()
    was = git.ls_tree_blobs(commit, root)
    now = git.hash_working_paths(root)
    old: dict[str, bytes | None] = {}
    new: dict[str, bytes | None] = {}
    for path in sorted(was.keys() | now.keys()):
        law_path = ".intent" + path[len(root) :]
        if was.get(path) == now.get(path) or not judged(law_path):
            continue
        old[law_path] = git.committed_bytes(path, commit) if path in was else None
        new[law_path] = (top / path).read_bytes() if path in now else None
        before = old[law_path]
        if before is not None and not readable(law_path, before):
            return not_compared(base, f"{law_path} at {base} cannot be parsed")
    return {
        "base": base,
        "base_commit": commit,
        "compared": True,
        "reason": None,
        "rules": [w.as_dict() for w in compute_warnings(old, new) if w.weakening],
    }


__all__ = ["loosened_rules", "not_compared"]
