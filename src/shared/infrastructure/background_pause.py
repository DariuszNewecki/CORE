# src/shared/infrastructure/background_pause.py

"""Is CORE's background work paused because its code changed? (ADR-030)

An acting worker does not act once ``src/`` on disk differs from the code its
process loaded; CORE's own commit to ``src/`` is such a change. Only that
process knows what it loaded, so it writes the identity as the second line of
its PID file at start. This module lets another process -- the command that
shows the status, the API that takes an approval -- say that work waits, why,
and how to resume it.

It only reports. Nothing here pauses, resumes or restarts anything; the
decision stays with ``code_identity`` in the worker's own process.

An installed release (``release:`` identity) is not reported: a deploy
restarts its services.
"""

from __future__ import annotations

from pathlib import Path

from shared.infrastructure.code_identity import compute_code_identity
from shared.infrastructure.git_service import GitService
from shared.logger import getLogger
from shared.path_resolver import PathResolver


logger = getLogger(__name__)

# The processes that host acting workers; the audit sensors only look.
_ACTING_PID_FILES = (
    "core-daemon-worker-proposal_consumer_worker.pid",
    "core-daemon.pid",
)
# The second line of the PID file when the identity could not be computed: the
# worker fails closed then, so its work is paused too.
IDENTITY_UNKNOWN = "unknown"


# ID: 8d2b6e15-47fa-4c39-a0d8-1e95c73f6b24
def pid_file_text(pid: int, identity: str | None) -> str:
    """What a daemon process writes in its PID file."""
    return f"{pid}\n{identity or IDENTITY_UNKNOWN}\n"


# ID: f35a0c7e-9b41-4e6d-8257-d6c1048be93a
def paused_notice(repo_root: Path) -> str | None:
    """One paragraph for the user when running background work is paused, else
    None. Never raises, because it accompanies an answer that stands without
    it; a check that failed says so and is never read as "not paused"."""
    try:
        return _notice(Path(repo_root))
    except Exception as exc:
        logger.warning("could not check whether background work is paused: %s", exc)
        return "Could not check whether CORE's work is paused."


def _notice(repo_root: Path) -> str | None:
    run_dir = PathResolver(repo_root).run_dir
    on_disk: str | None = None
    for name in _ACTING_PID_FILES:
        process = _running(run_dir / name)
        if process is None:
            continue
        pid, loaded = process
        if loaded.startswith("release:"):
            continue
        if loaded != IDENTITY_UNKNOWN:
            on_disk = on_disk or compute_code_identity(GitService(repo_root))
            if loaded == on_disk:
                continue
            why = (
                "the code in src/ changed after it started (a change CORE "
                "committed itself counts too), and CORE does not act on old code"
            )
        else:
            why = "CORE could not establish which code it is running"
        return (
            f"CORE's work is PAUSED: {why}. Approved proposals wait until you "
            f"resume it. To resume, run: {_resume_command(repo_root, pid)}"
        )
    return None


def _running(pid_file: Path) -> tuple[int, str] | None:
    """(PID, loaded identity) of the live daemon process behind *pid_file*;
    None when there is none, or it started before identities were written."""
    try:
        pid, loaded = pid_file.read_text(encoding="utf-8").split()
        command = Path(f"/proc/{int(pid)}/cmdline").read_bytes()
    except (OSError, ValueError):
        return None
    return (int(pid), loaded) if b"daemon\0start" in command else None


def _resume_command(repo_root: Path, pid: int) -> str:
    """The restart that fits how this process was started."""
    try:
        cgroup = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8")
    except OSError:
        cgroup = ""
    if "/core-daemon" in cgroup:  # a systemd unit
        return "core-admin daemon restart"
    if (repo_root / "start.sh").exists():  # a --bare install
        return "./stop.sh && ./start.sh"
    return "make daemon-restart"


__all__ = ["IDENTITY_UNKNOWN", "paused_notice", "pid_file_text"]
