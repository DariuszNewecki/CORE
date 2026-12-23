"""Another process can say that background work is paused (ADR-030)."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from shared.infrastructure.background_pause import paused_notice, pid_file_text
from shared.infrastructure.code_identity import compute_code_identity
from shared.infrastructure.git_service import GitService


WORKER = "core-daemon-worker-proposal_consumer_worker.pid"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("A = 1\n")
    (tmp_path / "var" / "run").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def daemon() -> Iterator[int]:
    """A live process whose command line reads as a CORE daemon's."""
    process = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)", "daemon", "start"]
    )
    yield process.pid
    process.kill()
    process.wait()


def _started(repo: Path, pid: int, name: str = WORKER, identity: str = "") -> None:
    identity = identity or compute_code_identity(GitService(repo))
    (repo / "var/run" / name).write_text(pid_file_text(pid, identity))


@pytest.mark.parametrize("name", [WORKER, "core-daemon.pid"])
def test_a_change_to_src_pauses_and_says_why_and_how(
    repo: Path, daemon: int, name: str
) -> None:
    _started(repo, daemon, name)
    assert paused_notice(repo) is None
    (repo / "src" / "a.py").write_text("A = 2\n")
    notice = paused_notice(repo)
    assert notice is not None
    assert "PAUSED" in notice and "src/ changed" in notice
    assert notice.endswith("To resume, run: make daemon-restart")
    # Restarted: the new process loaded the code on disk.
    _started(repo, daemon, name)
    assert paused_notice(repo) is None


def test_a_change_elsewhere_does_not_pause(repo: Path, daemon: int) -> None:
    _started(repo, daemon)
    (repo / "README.md").write_text("x\n")
    assert paused_notice(repo) is None


def test_a_bare_install_is_told_its_own_command(repo: Path, daemon: int) -> None:
    (repo / "start.sh").write_text("")
    _started(repo, daemon, identity="other")
    assert (paused_notice(repo) or "").endswith("./stop.sh && ./start.sh")


def test_unknown_code_is_paused_too(repo: Path, daemon: int) -> None:
    (repo / "var/run" / WORKER).write_text(pid_file_text(daemon, None))
    assert "could not establish" in (paused_notice(repo) or "")


def test_nothing_is_said_without_a_live_daemon(repo: Path, daemon: int) -> None:
    assert paused_notice(repo) is None
    _started(repo, 2**22 + 1, identity="other")
    assert paused_notice(repo) is None
    # Another program that got the PID, a release, an older daemon's file.
    _started(repo, 1, identity="other")
    assert paused_notice(repo) is None
    _started(repo, daemon, identity="release:abc:def")
    assert paused_notice(repo) is None
    (repo / "var/run" / WORKER).write_text(f"{daemon}\n")
    assert paused_notice(repo) is None


def test_a_failed_check_never_raises(repo: Path, daemon: int, monkeypatch) -> None:
    _started(repo, daemon)

    def _boom(*_: object) -> str:
        raise RuntimeError("git failed")

    monkeypatch.setattr(
        "shared.infrastructure.background_pause.compute_code_identity", _boom
    )
    assert "Could not check" in (paused_notice(repo) or "")
