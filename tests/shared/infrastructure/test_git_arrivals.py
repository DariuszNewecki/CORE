# tests/shared/infrastructure/test_git_arrivals.py
"""GitService.arrivals: when the checkout came to hold a commit."""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from shared.infrastructure.git_service import GitService


def _git(repo: Path, *args: str, hour: int = 0) -> str:
    when = f"2027-01-01T{hour:02d}:00:00+00:00"
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env=os.environ | {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
    )
    return done.stdout.strip()


def _commit(repo: Path, hour: int) -> str:
    _git(repo, "commit", "-q", "--allow-empty", "-m", f"at {hour}", hour=hour)
    return _git(repo, "rev-parse", "HEAD")


def test_a_commit_arrives_when_the_checkout_moves_to_it(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    root = _commit(tmp_path, 1)
    _git(tmp_path, "checkout", "-q", "-b", "upstream", hour=1)
    delivered = _commit(tmp_path, 2)
    withdrawn = _commit(tmp_path, 3)
    _git(tmp_path, "checkout", "-q", "main", hour=4)
    git = GitService(tmp_path)
    since = datetime(2027, 1, 1, 4, 30, tzinfo=UTC)
    assert git.arrivals(since) == {}

    # As RepoSync moves CORE's clone: update-ref, hours after the commit.
    _git(tmp_path, "update-ref", "refs/heads/main", withdrawn, hour=9)
    nine = datetime(2027, 1, 1, 9, tzinfo=UTC)
    assert git.arrivals(since) == {delivered: nine, withdrawn: nine}
    assert git.arrivals(nine) == {}

    _git(tmp_path, "update-ref", "refs/heads/main", delivered, hour=10)
    assert git.arrivals(since) == {delivered: nine}
    assert root not in git.arrivals(since)


def test_without_a_reflog_it_does_not_guess(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "core.logAllRefUpdates", "false")
    _commit(tmp_path, 1)
    with pytest.raises(ValueError, match="no reflog"):
        GitService(tmp_path).arrivals(datetime(2027, 1, 1, tzinfo=UTC))
