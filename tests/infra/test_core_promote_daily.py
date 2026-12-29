"""core-promote-daily.sh runs only approved code (review findings F2, F3).

The daily promotion runs the live release's own core-admin in a worktree at
the live commit, never main's code, and checks core-claude's gh login by a
real call before it relies on it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "infra/scripts/core-promote-daily.sh"

FAKE_GH = """#!/bin/bash
echo "$*" >> "$GH_LOG"
case "$1 $2" in
  "auth token") echo bot-token ;;
  "api repos/DariuszNewecki/CORE") echo "${FAKE_PUSH:-true}" ;;
  "pr list") echo "${FAKE_OPEN:-0}" ;;
  "pr create") [ -n "${FAKE_CREATE_FAIL:-}" ] && exit 1; echo https://github.com/DariuszNewecki/CORE/pull/9 ;;
  "pr merge") ;;
  *) echo "unexpected gh $*" >&2; exit 2 ;;
esac
"""

FAKE_CORE_ADMIN = """#!/bin/bash
{
  echo "args=$*"
  echo "cwd=$(git rev-parse HEAD)"
  echo "token=$CORE_GITHUB_TOKEN"
} > "$RECORD"
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, message: str) -> None:
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    _git(repo, *ident, "commit", "-q", "--allow-empty", "-m", message)


@pytest.fixture
def host(tmp_path: Path) -> dict:
    repo = tmp_path / "dev"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, "live")
    live = _git(repo, "rev-parse", "HEAD")
    _commit(repo, "main, not approved")
    _git(repo, "remote", "add", "origin", str(repo))

    release = tmp_path / "releases" / live
    (release / "venv/bin").mkdir(parents=True)
    admin = release / "venv/bin/core-admin"
    admin.write_text(FAKE_CORE_ADMIN)
    admin.chmod(0o755)
    current = tmp_path / "current"
    current.symlink_to(release)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CORE_DEV_REPO": str(repo),
        "CORE_CURRENT": str(current),
        "RECORD": str(tmp_path / "record"),
        "GH_LOG": str(tmp_path / "gh.log"),
    }
    return {
        "env": env,
        "live": live,
        "record": tmp_path / "record",
        "current": current,
        "repo": repo,
        "gh_log": tmp_path / "gh.log",
    }


def _run(host: dict, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        env={**host["env"], **env},
        capture_output=True,
        text=True,
    )


def test_runs_the_live_releases_core_admin_at_the_live_commit(host: dict) -> None:
    result = _run(host)
    assert result.returncode == 0, result.stderr
    record = host["record"].read_text()
    assert "args=--readonly promote propose\n" in record
    assert f"cwd={host['live']}\n" in record  # not main's newer commit
    assert "token=bot-token\n" in record


def test_an_urgent_promotion_passes_its_flag(host: dict) -> None:
    assert _run(host, "--urgent").returncode == 0
    assert "args=--readonly promote propose --urgent\n" in host["record"].read_text()


def test_a_login_that_cannot_write_stops_before_proposing(host: dict) -> None:
    result = _run(host, FAKE_PUSH="false")
    assert result.returncode == 1
    assert "cannot write" in result.stderr
    assert not host["record"].exists()


def test_a_current_that_is_not_a_release_stops(host: dict, tmp_path: Path) -> None:
    host["current"].unlink()
    host["current"].symlink_to(tmp_path)
    result = _run(host)
    assert result.returncode == 1
    assert not host["record"].exists()


def test_the_script_never_runs_or_reads_mains_code() -> None:
    text = SCRIPT.read_text()
    assert "origin/main:" not in text  # never git show main's files
    (worktree,) = [line for line in text.splitlines() if "worktree add" in line]
    assert worktree.rstrip().endswith('"$live"')


# -- #1252: the pull request for CORE's generated tests -------------------------


def _test_gen(host: dict) -> None:
    repo = host["repo"]
    _git(repo, "checkout", "-q", "-b", "core/test-gen")
    _commit(repo, "test: a generated test")
    _git(repo, "checkout", "-q", "main")


def _gh_calls(host: dict) -> list[str]:
    return host["gh_log"].read_text().splitlines()


def test_generated_tests_ahead_of_main_get_one_pull_request(host: dict) -> None:
    _test_gen(host)
    result = _run(host)
    assert result.returncode == 0, result.stderr
    calls = _gh_calls(host)
    (create,) = [c for c in calls if c.startswith("pr create")]
    assert "--head core/test-gen" in create and "--base main" in create
    assert "#1252" in create
    assert any(c.startswith("pr merge") and "--auto" in c for c in calls)
    assert "args=--readonly promote propose" in host["record"].read_text()


def test_an_open_test_pull_request_is_not_opened_again(host: dict) -> None:
    _test_gen(host)
    assert _run(host, FAKE_OPEN="1").returncode == 0
    assert not [c for c in _gh_calls(host) if c.startswith("pr create")]


def test_no_test_branch_or_nothing_ahead_opens_nothing(host: dict) -> None:
    assert _run(host).returncode == 0  # no core/test-gen at all
    repo = host["repo"]
    _git(repo, "branch", "core/test-gen")  # at main: nothing ahead
    assert _run(host).returncode == 0
    assert not [c for c in _gh_calls(host) if c.startswith("pr create")]


def test_a_failed_test_delivery_never_stops_the_promotion(host: dict) -> None:
    _test_gen(host)
    result = _run(host, FAKE_CREATE_FAIL="1")
    assert result.returncode == 1
    assert "delivering core/test-gen failed" in result.stderr
    assert "args=--readonly promote propose" in host["record"].read_text()


# -- #1703: the cleaning of the development checkout -----------------------------

FAKE_REAPER = """#!/bin/bash
{
  echo "args=$*"
  echo "tokens=${GH_TOKEN:-}${GITHUB_TOKEN:-}${CORE_GITHUB_TOKEN:-}"
  echo "commit=$(git -C "$(dirname "$0")" rev-parse HEAD)"
  echo "python=$CORE_PYTHON"
} >> "$RECORD.cleaning"
exit "${FAKE_CLEANING_EXIT:-0}"
"""


@pytest.fixture
def cleaning_host(host: dict, tmp_path: Path) -> dict:
    """The host with a live commit that has the cleaner; main has another one."""
    repo = host["repo"]
    script = repo / "infra/scripts/claude-worktree-reap.sh"
    script.parent.mkdir(parents=True)
    for text, message in ((FAKE_REAPER, "live"), ("exit 99", "not approved")):
        script.write_text(text)
        _git(repo, "add", ".")
        _commit(repo, message)
    live = _git(repo, "rev-parse", "HEAD~1")
    release = tmp_path / "releases" / live
    host["current"].resolve().rename(release)
    host["current"].unlink()
    host["current"].symlink_to(release)
    return {**host, "live": live, "cleaning": tmp_path / "record.cleaning"}


def test_the_daily_run_cleans_once_with_live_code_and_no_token(
    cleaning_host: dict,
) -> None:
    result = _run(cleaning_host, GH_TOKEN="secret", CORE_GITHUB_TOKEN="secret")
    assert result.returncode == 0, result.stderr
    assert cleaning_host["cleaning"].read_text().splitlines() == [
        f"args=--clean-checkout {cleaning_host['repo']}",
        "tokens=",
        f"commit={cleaning_host['live']}",
        f"python={cleaning_host['current']}/venv/bin/python",
    ]


def test_an_urgent_promotion_does_not_clean(cleaning_host: dict) -> None:
    assert _run(cleaning_host, "--urgent").returncode == 0
    assert not cleaning_host["cleaning"].exists()


def test_a_failed_cleaning_changes_nothing_else(cleaning_host: dict) -> None:
    _test_gen(cleaning_host)
    result = _run(cleaning_host, FAKE_CLEANING_EXIT="1")
    assert result.returncode == 0
    assert "cleaning the checkout failed" in result.stderr
    assert "args=--readonly promote propose" in cleaning_host["record"].read_text()
    assert [c for c in _gh_calls(cleaning_host) if c.startswith("pr create")]


def test_a_failed_test_delivery_does_not_stop_the_cleaning(cleaning_host: dict) -> None:
    _test_gen(cleaning_host)
    assert _run(cleaning_host, FAKE_CREATE_FAIL="1").returncode == 1
    assert cleaning_host["cleaning"].exists()
