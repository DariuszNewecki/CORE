#!/usr/bin/env python3
"""Keeps the development checkout clean by fixed rules (#1703).

Called by ``claude-worktree-reap.sh --clean-checkout <checkout>`` from the daily
job. The days per group, the cap and the mode come from the ``checkout_cleaner``
section of ``.intent/enforcement/config/operational_config.yaml`` in the same
commit as this script. Without that section nothing is deleted.

Every run overwrites one list, ``var/reports/checkout-cleaning.md``: what the
rules delete, what they keep and why, and what no rule covers. The last part
holds names and sizes only.

What is not certain stays: a folder that cannot be read completely, a git
repository whose commits are not all on ``origin/main``, a symlink. Everything
is checked a second time directly before it is deleted.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


REPORT = "var/reports/checkout-cleaning.md"
MAIN = "refs/remotes/origin/main"
DAY = 86400.0

TMP, WORKTREES, BRANCHES = "var/tmp", "worktrees", "branches"
COVERAGE, DIST = "reports/htmlcov", "dist"
WORKTREE_ROOTS = ("var/tmp", ".claude/worktrees")
COVERED = ("var/tmp", ".claude/worktrees", "reports/htmlcov", "dist")
# Folders whose children are listed one by one when no rule covers them.
CONTAINERS = ("var", "reports", ".claude")

PROTECTED_BRANCHES = ("main", "live", "core/test-gen")
CACHES = {"__pycache__", ".ruff_cache", ".mypy_cache", ".pytest_cache"}
LOCAL_SETTINGS = ".claude/settings.local.json"
PACKAGES = (".whl", ".tar.gz")


class Unknown(Exception):
    """Something could not be established, so the item stays."""


@dataclass
class Item:
    group: str
    name: str
    size: int | None = None
    used: float | None = None
    keep: str | None = None  # why it stays; None = the rules delete it
    check: Callable[[], Item] | None = None
    remove: Callable[[], None] | None = None


@dataclass
class Tree:
    size: int = 0
    newest: float = 0.0
    unreadable: bool = False
    unwritable: bool = False
    pinned: bool = False
    repos: list[Path] = field(default_factory=list)
    bare: bool = False


def git(where: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}
    done = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-C", str(where), *args],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="surrogateescape",
        timeout=120,
    )
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["no reason given"])[0]
        raise Unknown(f"git {args[0]} failed: {reason}")
    return done.stdout


def scan(path: Path) -> Tree:
    """Size, newest use and contents of a file or folder; follows no symlink.

    The folder's own date counts too: an unpacked archive keeps old file dates.
    """
    tree = Tree(newest=path.lstat().st_mtime)
    if not path.is_dir():
        tree.size = path.lstat().st_size
        tree.unreadable = not os.access(path, os.R_OK)
        tree.pinned = path.name == ".keep"
        return tree

    def failed(_: OSError) -> None:
        tree.unreadable = True

    for folder, dirs, files in os.walk(path, onerror=failed):
        here = Path(folder)
        tree.unwritable |= not os.access(here, os.W_OK | os.X_OK)
        tree.pinned |= ".keep" in files or ".keep" in dirs
        if ".git" in dirs or ".git" in files:
            tree.repos.append(here)
        if here.name != ".git" and "HEAD" in files and {"objects", "refs"} <= {*dirs}:
            tree.bare = True
        for name in files:
            try:
                info = (here / name).lstat()
                tree.size += info.st_size
                tree.newest = max(tree.newest, info.st_mtime)
                if not (here / name).is_symlink():
                    tree.unreadable |= not os.access(here / name, os.R_OK)
            except OSError:
                tree.unreadable = True
    return tree


class Cleaner:
    def __init__(self, checkout: Path, settings: Any, now: float) -> None:
        self.root = checkout.resolve()
        self.now = now
        self.delete = getattr(settings, "mode", None) == "delete"
        self.days = {
            TMP: getattr(settings, "tmp_days", None),
            WORKTREES: getattr(settings, "worktree_days", None),
            BRANCHES: getattr(settings, "branch_days", None),
            COVERAGE: getattr(settings, "coverage_days", None),
            DIST: getattr(settings, "dist_days", None),
        }
        self.cap = max(getattr(settings, "max_deletions_per_run", None) or 0, 0)
        top = git(self.root, "rev-parse", "--show-toplevel").strip()
        if Path(top).resolve() != self.root or not (self.root / ".git").is_dir():
            raise Unknown(f"{checkout} is not a main git checkout")

    # -- what the rules say ----------------------------------------------------

    def age_reason(self, item: Item) -> str | None:
        limit = self.days[item.group]
        if limit is None or limit < 1:
            return "no limit is set for this group"
        if item.used is None:
            return "no recorded use, so its age is unknown"
        if self.now - item.used <= limit * DAY:
            return f"used in the last {limit} days"
        return None

    def on_main(self, commit: str) -> bool:
        try:
            git(self.root, "merge-base", "--is-ancestor", commit, MAIN)
        except Unknown:
            return False
        return True

    def unique_files(self, work: Path) -> str | None:
        """Why this working tree may hold something that exists nowhere else."""
        if git(work, "status", "--porcelain", "-uall", "--ignore-submodules=none"):
            return "changed or untracked files"
        # 'S' and lower case: files git was told not to look at.
        for line in git(work, "ls-files", "-v").splitlines():
            if line[0] == "S" or line[0].islower():
                return "files that git does not compare"
        ignored = git(work, "ls-files", "-o", "-i", "--exclude-standard", "-z")
        for name in filter(None, ignored.split("\0")):
            if CACHES & set(Path(name).parts):
                continue
            if name == LOCAL_SETTINGS and self.same_as_checkout(work, name):
                continue
            return "ignored files that are not a cache"
        return None

    def same_as_checkout(self, work: Path, name: str) -> bool:
        ours, theirs = self.root / name, work / name
        if theirs.is_symlink() or not ours.is_file():
            return False
        return ours.read_bytes() == theirs.read_bytes()

    def unique_in_clone(self, clone: Path) -> str | None:
        meta = clone / ".git"
        if meta.is_symlink() or not meta.is_dir():
            return "holds part of another git repository"
        if any((meta / name).exists() for name in ("worktrees", "modules")):
            return "holds a git clone with worktrees or submodules"
        tips = {git(clone, "rev-parse", "--verify", "HEAD^{commit}").strip()}
        for ref in git(clone, "for-each-ref", "--format=%(refname)").split():
            if ref == "refs/stash":
                return "holds a git clone with a stash"
            if not ref.startswith("refs/remotes/"):
                tips.add(git(clone, "rev-parse", "--verify", ref + "^{commit}").strip())
        if not all(self.on_main(tip) for tip in tips):
            return "holds a git clone with commits that are not on origin/main"
        found = self.unique_files(clone)
        return f"holds a git clone with {found}" if found else None

    # -- the groups ------------------------------------------------------------

    def registered(self) -> dict[Path, dict[str, str]]:
        found: dict[Path, dict[str, str]] = {}
        listing = git(self.root, "worktree", "list", "--porcelain", "-z")
        for block in listing.split("\0\0"):
            fields = dict(
                [*line.split(" ", 1), ""][:2] for line in block.split("\0") if line
            )
            if "worktree" in fields:
                found[Path(fields["worktree"]).resolve()] = fields
        return found

    def children(self, rel: str) -> list[Path]:
        folder = self.root
        for part in Path(rel).parts:
            folder = folder / part
            if folder.is_symlink():
                raise Unknown("the folder is a symlink")
        return sorted(folder.iterdir()) if folder.is_dir() else []

    def path_item(self, group: str, path: Path) -> Item:
        name = str(path.relative_to(self.root))
        item = Item(group, name, check=lambda: self.path_item(group, path))
        if path.is_symlink():
            item.keep = "a symlink"
            return item
        try:
            tree = scan(path)
            item.size, item.used = tree.size, tree.newest
            item.keep = self.path_reason(group, path, tree) or self.age_reason(item)
        except (OSError, Unknown, subprocess.TimeoutExpired) as exc:
            item.keep = f"could not be checked ({exc})"
        item.remove = lambda: self.remove_path(path)
        return item

    def path_reason(self, group: str, path: Path, tree: Tree) -> str | None:
        if tree.unreadable:
            return "cannot be read completely"
        if tree.pinned:
            return "pinned by .keep"
        if tree.unwritable or not os.access(path.parent, os.W_OK):
            return "this account may not remove it"
        if group == DIST and not (path.is_file() and path.name.endswith(PACKAGES)):
            return "not a built package"
        if git(self.root, "ls-files", "--", str(path.relative_to(self.root))):
            return "tracked by git"
        if any(path in (work, *work.parents) for work in self.registered()):
            return "holds a registered worktree"
        if group == TMP and path.name.startswith("wt-") and path.is_dir():
            files = (p for p in path.rglob("*") if p.is_symlink() or not p.is_dir())
            if any(p.name != ".git" for p in files):
                return "a worktree folder that is not registered but holds files"
            if (path / ".git").is_file():
                return None  # nothing left but the pointer
        if tree.bare:
            return "holds a bare git repository"
        for clone in tree.repos:
            found = self.unique_in_clone(clone)
            if found:
                return found
        return None

    def remove_path(self, path: Path) -> None:
        if path.is_symlink() or path.parent.resolve() != path.parent:
            raise Unknown("the path leads elsewhere")
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()

    def worktree_item(self, path: Path) -> Item:
        name = str(path.relative_to(self.root))
        item = Item(WORKTREES, name, check=lambda: self.worktree_item(path))
        try:
            item.keep = self.worktree_reason(path, item) or self.age_reason(item)
        except (OSError, Unknown, subprocess.TimeoutExpired) as exc:
            item.keep = f"could not be checked ({exc})"
        item.remove = lambda: void(git(self.root, "worktree", "remove", str(path)))
        return item

    def worktree_reason(self, path: Path, item: Item) -> str | None:
        fields = self.registered().get(path)
        if fields is None:
            return "not a registered worktree"
        if not path.is_dir():
            return "its folder is gone"
        tree = scan(path)
        used = last_recorded(
            git(path, "log", "-g", "-1", "--format=%gd", "--date=unix")
        )
        item.size, item.used = tree.size, max(tree.newest, used or 0.0)
        if tree.unreadable:
            return "cannot be read completely"
        if "locked" in fields:
            return "locked"
        if tree.bare or tree.repos != [path]:
            return "holds another git repository"
        if any(path in other.parents for other in self.registered()):
            return "holds another worktree"
        if not self.on_main(
            git(path, "rev-parse", "--verify", "HEAD^{commit}").strip()
        ):
            return "its last commit is not on origin/main"
        return self.unique_files(path)

    def branch_item(self, name: str) -> Item:
        item = Item(BRANCHES, name, check=lambda: self.branch_item(name))
        ref = f"refs/heads/{name}"
        try:
            item.used = last_recorded(
                git(
                    self.root,
                    "log",
                    "-g",
                    "-1",
                    "--format=%gd",
                    "--date=unix",
                    ref,
                    "--",
                )
            )
            where = git(self.root, "for-each-ref", "--format=%(worktreepath)", ref)
            if name in PROTECTED_BRANCHES or name.startswith("promote/"):
                item.keep = "never removed"
            elif where.strip():
                item.keep = "checked out in a worktree"
            elif not self.on_main(ref):
                item.keep = "its last commit is not on origin/main"
            else:
                item.keep = self.age_reason(item)
        except (OSError, Unknown, subprocess.TimeoutExpired) as exc:
            item.keep = f"could not be checked ({exc})"
        # -D: `git branch -d` compares with the checked-out commit, which lags
        # behind origin/main here. on_main() above is the check.
        item.remove = lambda: void(git(self.root, "branch", "-q", "-D", "--", name))
        return item

    def items(self) -> Iterator[Item]:
        worktrees = self.registered()
        inside = [self.root / rel for rel in WORKTREE_ROOTS]
        for path in worktrees:
            if any(root in path.parents for root in inside):
                yield self.worktree_item(path)
        yield from self.guarded(
            WORKTREES,
            ".claude/worktrees",
            lambda p: None if p in worktrees else self.worktree_item(p),
        )
        yield from self.guarded(
            TMP, TMP, lambda p: None if p in worktrees else self.path_item(TMP, p)
        )
        yield from self.guarded(
            COVERAGE,
            "reports",
            lambda p: self.path_item(COVERAGE, p) if p.name == "htmlcov" else None,
        )
        yield from self.guarded(DIST, DIST, lambda p: self.path_item(DIST, p))
        names = git(
            self.root, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads"
        )
        for name in names.splitlines():
            yield self.branch_item(name)

    def guarded(
        self, group: str, rel: str, one: Callable[[Path], Item | None]
    ) -> Iterator[Item]:
        try:
            paths = self.children(rel)
        except (OSError, Unknown) as exc:
            yield Item(group, rel, keep=f"could not be checked ({exc})")
            return
        for path in paths:
            item = one(path)
            if item:
                yield item

    def uncovered(self) -> list[tuple[str, int, str]]:
        """Top-level names no rule covers, with size and a note; no contents."""
        sizes: Counter[str] = Counter()
        notes: dict[str, str] = {}

        def key(name: str) -> str:
            parts = name.rstrip("/").split("/")
            return "/".join(parts[: 2 if parts[0] in CONTAINERS else 1])

        for name in git(self.root, "ls-files", "-o", "-z").split("\0"):
            if not name or key(name) in COVERED:
                continue
            path = self.root / name
            try:
                nested = name.endswith("/")
                sizes[key(name)] += scan(path).size if nested else path.lstat().st_size
            except OSError:
                notes[key(name)] = "size incomplete"
        for folder in (self.root, *(self.root / name for name in CONTAINERS)):
            if folder.is_symlink() or not folder.is_dir():
                continue
            for path in folder.iterdir():
                name = str(path.relative_to(self.root))
                if path.is_symlink() or name in COVERED or not path.is_dir():
                    continue
                if not os.access(path, os.R_OK | os.X_OK):
                    sizes[name] += 0
                    notes[name] = "not readable"
        sizes[".git"] = scan(self.root / ".git").size
        return [(n, s, notes.get(n, "")) for n, s in sizes.most_common()]

    # -- the run ---------------------------------------------------------------

    def run(self) -> str:
        self.children(str(Path(REPORT).parent))  # no list, no cleaning
        found = list(self.items())
        due = sorted((i for i in found if not i.keep), key=lambda i: i.used or 0.0)
        chosen, later = due[: self.cap], due[self.cap :]
        for item in later:
            item.keep = f"over the limit of {self.cap} deletions per run"
        deleted = [i for i in chosen if self.remove(i)] if self.delete else []
        gone = deleted if self.delete else chosen
        kept = [i for i in found if i.keep]
        self.write(self.render(gone, kept))
        verb = "deleted" if self.delete else "would delete"
        return f"checkout-cleaner: {verb} {len(gone)}, keeps {len(kept)}; see {REPORT}"

    def remove(self, item: Item) -> bool:
        """Checks once more and deletes; a failure only keeps this item."""
        assert item.check and item.remove
        try:
            again = item.check()
            item.keep = again.keep
            if item.keep:
                return False
            item.remove()
        except (OSError, Unknown, subprocess.TimeoutExpired) as exc:
            item.keep = f"deleting it failed ({exc})"
            return False
        return True

    def render(self, gone: list[Item], kept: list[Item]) -> str:
        verb = "Deleted" if self.delete else "Would delete"
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.now))
        out = [
            "# Cleaning of the development checkout",
            "",
            f"{when}, mode: {'delete' if self.delete else 'report, nothing was deleted'}."
            f" At most {self.cap} deletions per run. Overwritten by every run (#1703).",
            "",
            f"| Group | Limit in days | {verb} | Size | Kept |",
            "|---|---|---|---|---|",
        ]
        for group, days in self.days.items():
            mine = [i for i in gone if i.group == group]
            size = human(sum(i.size or 0 for i in mine))
            rest = sum(i.group == group for i in kept)
            out.append(
                f"| {group} | {days or 'not set'} | {len(mine)} | {size} | {rest} |"
            )
        out += ["", f"## {verb}", "", "| Group | Name | Size | Age in days |"]
        out += ["|---|---|---|---|"]
        out += [f"| {self.row(i)} |" for i in gone]
        out += ["", "## Kept", "", "| Group | Name | Size | Age in days | Why |"]
        out += ["|---|---|---|---|---|"]
        out += [f"| {self.row(i)} | {cell(i.keep or '')} |" for i in kept]
        out += ["", "## Not covered by any rule", "", "| Name | Size | Note |"]
        out += ["|---|---|---|"]
        out += [
            f"| {cell(n)} | {human(s)} | {note} |" for n, s, note in self.uncovered()
        ]
        return "\n".join(out) + "\n"

    def row(self, item: Item) -> str:
        size = "-" if item.size is None else human(item.size)
        age = "-" if item.used is None else f"{max(self.now - item.used, 0) / DAY:.0f}"
        return f"{item.group} | {cell(item.name)} | {size} | {age}"

    def write(self, text: str) -> None:
        target = self.root / REPORT
        target.parent.mkdir(parents=True, exist_ok=True)
        draft = target.with_suffix(".new")
        draft.unlink(missing_ok=True)
        draft.write_text(text, encoding="utf-8", errors="backslashreplace")
        draft.replace(target)


def void(_: object) -> None:
    return None


def last_recorded(selector: str) -> float | None:
    """The time in a reflog selector such as ``HEAD@{1798059402}``."""
    stamp = selector.strip().rpartition("@{")[2].rstrip("}")
    return float(stamp) if stamp.isdigit() else None


def cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def human(size: int) -> str:
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB"
    return f"{size / 1000:.1f} kB"


def load_settings() -> Any:
    """The settings of this script's own commit; None when they cannot be read."""
    os.environ["MIND"] = str(Path(__file__).resolve().parents[2] / ".intent")
    try:
        from shared.infrastructure.intent.operational_config import (
            load_operational_config,
        )

        return load_operational_config().checkout_cleaner
    except Exception as exc:
        print(
            f"checkout-cleaner: no settings, deletes nothing ({exc})", file=sys.stderr
        )
        return None


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: checkout_cleaner.py <checkout>", file=sys.stderr)
        return 2
    settings = load_settings()
    try:
        print(Cleaner(Path(argv[0]), settings, time.time()).run())
    except (OSError, Unknown, subprocess.TimeoutExpired) as exc:
        print(f"checkout-cleaner: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
