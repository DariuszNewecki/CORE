"""The cleaner of the development checkout (#1703).

Every test works on a repository in a temporary folder.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import yaml

from shared.infrastructure.intent.operational_config import (
    CheckoutCleanerConfig,
    _load_from_sec,
)


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "infra/scripts/checkout_cleaner.py"
REAPER = ROOT / "infra/scripts/claude-worktree-reap.sh"
LAW = ROOT / ".intent/enforcement/config/operational_config.yaml"

NOW = 1_800_000_000
DAY = 86400
LIMITS = {"tmp": 7, "worktree": 7, "branch": 7, "coverage": 14, "dist": 30}
JUST_BEFORE, JUST_AFTER = 60, -60  # seconds left until the limit


@pytest.fixture(scope="module")
def cleaner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("checkout_cleaner", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _git(where: Path, *args: str, at: float = NOW - 90 * DAY) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {
        "GIT_COMMITTER_DATE": f"{int(at)} +0000",
        "GIT_AUTHOR_DATE": f"{int(at)} +0000",
        "GIT_CONFIG_GLOBAL": "/dev/null",
    }
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(
        ["git", "-C", str(where), *ident, *args],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _age(path: Path, when: float) -> None:
    for item in [*path.rglob("*"), path]:
        if not item.is_symlink():
            os.utime(item, (when, when))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "checkout"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    (path / ".gitignore").write_text(
        "var/*\nreports/\ndist/\n.claude/\n__pycache__/\n*.local\n"
    )
    (path / "code.py").write_text("x = 1\n")
    _git(path, "add", ".")
    _git(path, "commit", "-q", "-m", "first")
    _git(path, "update-ref", "refs/remotes/origin/main", "HEAD")
    (path / "var/tmp").mkdir(parents=True)
    return path


def _limit(group: str, left: float) -> float:
    return NOW - LIMITS[group] * DAY + left


def _settings(mode: str = "delete", cap: int | None = 200) -> CheckoutCleanerConfig:
    days = {f"{group}_days": limit for group, limit in LIMITS.items()}
    return CheckoutCleanerConfig(mode=mode, max_deletions_per_run=cap, **days)


def _run(cleaner: ModuleType, repo: Path, settings: object = None) -> str:
    cleaner.Cleaner(repo, settings or _settings(), NOW).run()
    return (repo / "var/reports/checkout-cleaning.md").read_text()


def _line(report: str, name: str) -> str:
    (line,) = [row for row in report.splitlines() if f"| {name} |" in row]
    return line


def _file(path: Path, when: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("content\n")
    os.utime(path, (when, when))
    return path


def _folder(path: Path, when: float) -> Path:
    _file(path / "inner/file.txt", when)
    _age(path, when)
    return path


def _worktree(repo: Path, name: str, when: float, root: str = "var/tmp") -> Path:
    path = repo / root / name
    _git(repo, "worktree", "add", "-q", "-b", f"b-{name}", str(path), at=when)
    _age(path, when)
    return path


def _clone(repo: Path, name: str) -> Path:
    path = repo / "var/tmp" / name
    _git(repo, "clone", "-q", str(repo), str(path))
    return path


OLD = NOW - 60 * DAY


# -- every group, both sides of its limit ----------------------------------------


def _make(repo: Path, kind: str, when: float) -> Path | str:
    if kind == "file":
        return _file(repo / "var/tmp/note.txt", when)
    if kind == "folder":
        return _folder(repo / "var/tmp/scratch", when)
    if kind == "clone":
        clone = _clone(repo, "clone")
        _age(clone, when)
        return clone
    if kind == "empty orphan":
        path = repo / "var/tmp/wt-gone"
        _file(path / ".git", when)
        _age(path, when)
        return path
    if kind == "worktree":
        return _worktree(repo, "wt-done", when)
    if kind == "claude worktree":
        return _worktree(repo, "session", when, ".claude/worktrees")
    if kind == "detached worktree":
        path = repo / "var/tmp/wt-detached"
        _git(repo, "worktree", "add", "-q", "--detach", str(path), at=when)
        _age(path, when)
        return path
    if kind == "coverage":
        return _folder(repo / "reports/htmlcov", when)
    if kind == "dist":
        return _file(repo / "dist/core-1.0-py3-none-any.whl", when)
    assert kind == "branch"
    _git(repo, "branch", "done", at=when)
    return "done"


def _exists(repo: Path, made: Path | str) -> bool:
    if isinstance(made, Path):
        return made.exists()
    return made in _git(repo, "branch", "--format=%(refname:short)").split()


KINDS = [
    ("file", "tmp"),
    ("folder", "tmp"),
    ("clone", "tmp"),
    ("empty orphan", "tmp"),
    ("worktree", "worktree"),
    ("claude worktree", "worktree"),
    ("detached worktree", "worktree"),
    ("branch", "branch"),
    ("coverage", "coverage"),
    ("dist", "dist"),
]


@pytest.mark.parametrize(("kind", "group"), KINDS)
def test_each_group_goes_only_after_its_limit(
    cleaner: ModuleType, repo: Path, kind: str, group: str
) -> None:
    made = _make(repo, kind, _limit(group, JUST_BEFORE))
    report = _run(cleaner, repo)
    assert _exists(repo, made)
    assert f"used in the last {LIMITS[group]} days" in report

    settings = _settings()
    cleaner.Cleaner(repo, settings, NOW + JUST_BEFORE - JUST_AFTER).run()
    assert not _exists(repo, made)


@pytest.mark.parametrize(("kind", "group"), KINDS)
def test_report_mode_lists_and_deletes_nothing(
    cleaner: ModuleType, repo: Path, kind: str, group: str
) -> None:
    made = _make(repo, kind, _limit(group, JUST_AFTER))
    report = _run(cleaner, repo, _settings("report"))
    assert _exists(repo, made)
    name = str(made.relative_to(repo)) if isinstance(made, Path) else made
    due = report.split("## Would delete")[1].split("## Kept")[0]
    assert f"| {name} |" in due


@pytest.mark.parametrize(
    "settings",
    [
        CheckoutCleanerConfig(),
        CheckoutCleanerConfig(mode="delete"),
        _settings("Delete"),
        _settings(cap=None),
        _settings(cap=0),
        SimpleNamespace(),
    ],
)
def test_missing_or_unknown_settings_delete_nothing(
    cleaner: ModuleType, repo: Path, settings: object
) -> None:
    made = [_make(repo, kind, OLD) for kind, _ in KINDS]
    cleaner.Cleaner(repo, settings, NOW).run()
    assert all(_exists(repo, one) for one in made)


def test_the_cap_holds_and_the_oldest_go_first(cleaner: ModuleType, repo: Path) -> None:
    files = [_file(repo / f"var/tmp/{n}.txt", OLD + n) for n in range(5)]
    report = _run(cleaner, repo, _settings(cap=3))
    assert [f.exists() for f in files] == [False, False, False, True, True]
    assert "over the limit of 3 deletions" in _line(report, "var/tmp/3.txt")


def test_a_folder_is_as_old_as_its_newest_file(cleaner: ModuleType, repo: Path) -> None:
    folder = _folder(repo / "var/tmp/scratch", OLD)
    os.utime(_file(folder / "inner/new.txt", OLD), (NOW, NOW))
    unpacked = _folder(repo / "var/tmp/unpacked", OLD)
    os.utime(unpacked, (NOW, NOW))  # old file dates, but put here today
    _run(cleaner, repo)
    assert folder.exists()
    assert unpacked.exists()


# -- unique work survives in delete mode -----------------------------------------


def _uncommitted(repo: Path, work: Path) -> None:
    (work / "code.py").write_text("x = 2\n")


def _hidden_change(repo: Path, work: Path) -> None:
    _git(work, "update-index", "--assume-unchanged", "code.py")
    (work / "code.py").write_text("x = 2\n")


def _untracked(repo: Path, work: Path) -> None:
    (work / "new.py").write_text("y = 1\n")


def _ignored(repo: Path, work: Path) -> None:
    (work / "notes.local").write_text("only here\n")


def _own_settings(repo: Path, work: Path) -> None:
    _file(repo / ".claude/settings.local.json", OLD).write_text("{}")
    _file(work / ".claude/settings.local.json", OLD).write_text('{"a": 1}')


def _unmerged(repo: Path, work: Path) -> None:
    _git(work, "commit", "-q", "--allow-empty", "-m", "own work", at=OLD)


@pytest.mark.parametrize("place", ["worktree", "clone"])
@pytest.mark.parametrize(
    "work",
    [_uncommitted, _hidden_change, _untracked, _ignored, _own_settings, _unmerged],
)
def test_unique_work_survives(
    cleaner: ModuleType, repo: Path, place: str, work
) -> None:
    path = _worktree(repo, "wt-a", OLD) if place == "worktree" else _clone(repo, "a")
    work(repo, path)
    _age(path, OLD)
    report = _run(cleaner, repo)
    assert path.exists()
    why = _line_kept(report, path, repo)
    assert "used in the last" not in why
    assert "could not be checked" not in why


def _line_kept(report: str, path: Path, repo: Path) -> str:
    kept = report.split("## Kept")[1].split("## Not covered")[0]
    return _line(kept, str(path.relative_to(repo)))


def test_caches_and_copied_settings_do_not_keep_a_worktree(
    cleaner: ModuleType, repo: Path
) -> None:
    path = _worktree(repo, "wt-a", OLD)
    _file(repo / ".claude/settings.local.json", OLD)
    _file(path / ".claude/settings.local.json", OLD)
    _file(path / "__pycache__/code.pyc", OLD)
    _age(path, OLD)
    _run(cleaner, repo)
    assert not path.exists()


def test_a_clone_with_work_on_another_branch_or_a_stash_stays(
    cleaner: ModuleType, repo: Path
) -> None:
    branch, stash = _clone(repo, "branch"), _clone(repo, "stash")
    _git(branch, "checkout", "-q", "-b", "side")
    _unmerged(repo, branch)
    _git(branch, "checkout", "-q", "main")
    _uncommitted(repo, stash)
    _git(stash, "stash", "-q")
    for clone in (branch, stash):
        _age(clone, OLD)
    report = _run(cleaner, repo)
    assert "not on origin/main" in _line_kept(report, branch, repo)
    assert "stash" in _line_kept(report, stash, repo)
    assert branch.exists()
    assert stash.exists()


def test_a_clone_deeper_in_a_folder_and_a_bare_one_stay(
    cleaner: ModuleType, repo: Path
) -> None:
    clone = _clone(repo, "outer/inner")
    _unmerged(repo, clone)
    bare = repo / "var/tmp/bare"
    _git(repo, "clone", "-q", "--bare", str(repo), str(bare))
    for path in (clone.parent, bare):
        _age(path, OLD)
    _run(cleaner, repo)
    assert clone.exists()
    assert bare.exists()


def test_an_unregistered_worktree_folder_with_files_stays(
    cleaner: ModuleType, repo: Path
) -> None:
    folder = _folder(repo / "var/tmp/wt-left", OLD)
    report = _run(cleaner, repo)
    assert folder.exists()
    assert "not registered" in _line_kept(report, folder, repo)


def test_keep_entries_stay(cleaner: ModuleType, repo: Path) -> None:
    pinned = _folder(repo / "var/tmp/pinned", OLD)
    _file(pinned / ".keep", OLD)
    marker = _file(repo / "var/tmp/.keep", OLD)
    _age(pinned, OLD)
    _run(cleaner, repo)
    assert (pinned / "inner/file.txt").exists()
    assert marker.exists()


def test_symlinks_and_their_targets_stay(
    cleaner: ModuleType, repo: Path, tmp_path: Path
) -> None:
    target = _folder(tmp_path / "target", OLD)
    link = repo / "var/tmp/link"
    link.symlink_to(target)
    folder = _folder(repo / "var/tmp/scratch", OLD)
    (folder / "inner/link").symlink_to(target)
    _age(folder, OLD)
    _run(cleaner, repo)
    assert link.is_symlink()
    assert not folder.exists()  # goes, with its link, but not the target
    assert (target / "inner/file.txt").exists()


def test_a_group_folder_that_is_a_symlink_is_left_alone(
    cleaner: ModuleType, repo: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    package = _file(outside / "core-1.0.tar.gz", OLD)
    (repo / "dist").symlink_to(outside)
    report = _run(cleaner, repo)
    assert package.exists()
    assert "the folder is a symlink" in report


def test_a_locked_worktree_stays(cleaner: ModuleType, repo: Path) -> None:
    path = _worktree(repo, "wt-a", OLD)
    _git(repo, "worktree", "lock", str(path))
    report = _run(cleaner, repo)
    assert path.exists()
    assert "locked" in _line_kept(report, path, repo)


def test_a_folder_around_a_registered_worktree_stays(
    cleaner: ModuleType, repo: Path
) -> None:
    path = _worktree(repo, "outer/wt-a", OLD)
    _untracked(repo, path)
    _age(path.parent, OLD)
    _run(cleaner, repo)
    assert (path / "new.py").exists()


def test_branches_that_must_stay(cleaner: ModuleType, repo: Path) -> None:
    for name in ("live", "core/test-gen", "promote/abc"):
        _git(repo, "branch", name, at=OLD)
    _worktree(repo, "wt-new", NOW)  # b-wt-new is checked out there
    _git(repo, "branch", "fresh", at=NOW)  # a new branch on an old commit
    _git(repo, "branch", "no-record", at=OLD)
    (repo / ".git/logs/refs/heads/no-record").unlink()
    _git(repo, "checkout", "-q", "-b", "own", at=OLD)
    _unmerged(repo, repo)
    _git(repo, "checkout", "-q", "main", at=OLD)
    before = _git(repo, "branch", "--format=%(refname:short)").split()
    report = _run(cleaner, repo)
    assert _git(repo, "branch", "--format=%(refname:short)").split() == before
    assert "not on origin/main" in _line(report, "own")


def test_a_branch_merged_after_the_checkout_was_updated_goes(
    cleaner: ModuleType, repo: Path
) -> None:
    _git(repo, "checkout", "-q", "-b", "merged", at=OLD)
    _unmerged(repo, repo)
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "checkout", "-q", "main", at=OLD)  # main stays behind origin/main
    _run(cleaner, repo)
    assert not _exists(repo, "merged")


def test_without_origin_main_no_git_work_is_deleted(
    cleaner: ModuleType, repo: Path
) -> None:
    made = [_make(repo, kind, OLD) for kind in ("clone", "worktree", "branch")]
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    _run(cleaner, repo)
    assert all(_exists(repo, one) for one in made)


def test_what_is_not_a_package_stays_in_dist(cleaner: ModuleType, repo: Path) -> None:
    other = _file(repo / "dist/notes.txt", OLD)
    _run(cleaner, repo)
    assert other.exists()


# -- one failure never stops the rest --------------------------------------------


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
def test_an_unreadable_folder_is_skipped_and_the_rest_goes_on(
    cleaner: ModuleType, repo: Path
) -> None:
    closed = _folder(repo / "var/tmp/a-closed", OLD)
    other = _file(repo / "var/tmp/z.txt", OLD)
    (closed / "inner").chmod(0)
    try:
        report = _run(cleaner, repo)
    finally:
        (closed / "inner").chmod(0o700)
    assert (closed / "inner/file.txt").exists()
    assert "cannot be read completely" in _line(report, "var/tmp/a-closed")
    assert not other.exists()


def test_a_failed_deletion_keeps_the_item_and_the_rest_goes_on(
    cleaner: ModuleType, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _folder(repo / "var/tmp/a", OLD)
    other = _file(repo / "var/tmp/z.txt", OLD + 1)

    def refuse(_: Path) -> None:
        raise OSError("refused")

    monkeypatch.setattr(cleaner.shutil, "rmtree", refuse)
    report = _run(cleaner, repo)
    assert folder.exists()
    assert "deleting it failed" in _line(report, "var/tmp/a")
    assert not other.exists()


# -- the list ----------------------------------------------------------------------


def test_the_list_names_what_no_rule_covers_without_contents(
    cleaner: ModuleType, repo: Path
) -> None:
    _file(repo / "var/archive/private-name.txt", OLD)
    _file(repo / "leftover/deep/private-name.txt", OLD)
    report = _run(cleaner, repo)
    rest = report.split("## Not covered by any rule")[1]
    assert "| var/archive |" in rest
    assert "| leftover |" in rest
    assert "private-name" not in report
    assert "| code.py |" not in rest  # git tracks it


def test_the_list_is_overwritten(cleaner: ModuleType, repo: Path) -> None:
    _run(cleaner, repo)
    _run(cleaner, repo)
    assert [p.name for p in (repo / "var/reports").iterdir()] == [
        "checkout-cleaning.md"
    ]


# -- settings and the way in ---------------------------------------------------------


def test_the_law_reports_and_the_defaults_delete_nothing() -> None:
    section = yaml.safe_load(LAW.read_text())["checkout_cleaner"]
    law = _load_from_sec(section, CheckoutCleanerConfig)
    assert law == _settings(section["mode"])
    assert _load_from_sec({}, CheckoutCleanerConfig) == CheckoutCleanerConfig()
    assert CheckoutCleanerConfig().mode == "report"
    broken = {"mode": ["delete"], "tmp_days": "7", "max_deletions_per_run": True}
    assert _load_from_sec(broken, CheckoutCleanerConfig) == CheckoutCleanerConfig()


def _reaper(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    return subprocess.run(
        ["bash", str(REAPER), *args],
        env={**clean, "PYTHONPATH": str(ROOT / "src"), **env},
        capture_output=True,
        text=True,
    )


def test_the_option_runs_the_cleaner_with_the_law_beside_it(repo: Path) -> None:
    result = _reaper(repo, "--clean-checkout", str(repo), CORE_PYTHON=sys.executable)
    assert result.returncode == 0, result.stderr
    report = (repo / "var/reports/checkout-cleaning.md").read_text()
    assert "| var/tmp | 7 |" in report


def test_without_the_option_the_reaper_does_what_it_did(
    repo: Path, tmp_path: Path
) -> None:
    note = _file(repo / "var/tmp/note.txt", OLD)
    orphan = _file(repo / "var/tmp/wt-orphan/.git", OLD).parent
    detached = repo / "var/tmp/wt-detached"
    _git(repo, "worktree", "add", "-q", "--detach", str(detached), at=OLD)
    # The copy lies in the repository, so the script finds it as its own.
    script = repo / "infra/scripts/claude-worktree-reap.sh"
    script.parent.mkdir(parents=True)
    script.write_text(REAPER.read_text())
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    result = subprocess.run(
        ["bash", str(script)], env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert note.exists()
    assert not orphan.exists()
    assert "(detached) unmerged" in result.stdout
    assert not (repo / "var/reports").exists()
