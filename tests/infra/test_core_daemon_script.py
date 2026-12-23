"""#1609, #1632: daemon, proposal worker and sensors start and stop together.

The real infra/scripts/core-daemon.sh runs with a fake `poetry` that stands in
for the three processes: it writes its PID file and its log line as they do.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MAIN = "var/run/core-daemon.pid"
SENSORS = "var/run/core-daemon-sensors.pid"
WORKER = "var/run/core-daemon-worker-proposal_consumer_worker.pid"
_POETRY = """#!/bin/bash
# called as: poetry run core-admin daemon start [--only <worker> | --sensors]
if [ "$4" = paused ]; then
  [ -z "$FAKE_PAUSED_FAILS" ] || exit 1
  [ -z "$FAKE_PAUSED" ] || echo "$FAKE_PAUSED"; exit 0
fi
name=daemon; pid=var/run/core-daemon.pid
if [ "$5" = --only ]; then name=worker; pid="var/run/core-daemon-worker-$6.pid"; fi
if [ "$5" = --sensors ]; then name=sensors; pid=var/run/core-daemon-sensors.pid; fi
printf '%s\nidentity\n' $$ > "$pid"
if [ "$FAKE_FAILS" = "$name" ]; then echo "no worker could be loaded"; rm "$pid"; exit 1; fi
[ "$FAKE_HANGS" = "$name" ] || echo "CORE daemon: 1 worker(s) started"
trap 'rm -f "$pid"; exit 0' TERM
while :; do sleep 0.1; done
"""


@pytest.fixture
def ws(tmp_path: Path) -> Iterator[Path]:
    (tmp_path / "infra/scripts").mkdir(parents=True)
    shutil.copy(ROOT / "infra/scripts/core-daemon.sh", tmp_path / "infra/scripts")
    fake = tmp_path / "poetry"
    fake.write_text(_POETRY)
    fake.chmod(0o755)
    yield tmp_path
    _control(tmp_path, "stop")


def _control(ws: Path, verb: str, **env: str) -> tuple[int, str]:
    done = subprocess.run(
        ["bash", str(ws / "infra/scripts/core-daemon.sh"), verb],
        env={**os.environ, "POETRY": str(ws / "poetry"), **env},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
        check=False,
    )
    return done.returncode, done.stdout


def _pid(ws: Path, rel: str) -> int:
    return int((ws / rel).read_text().splitlines()[0])


def _processes(ws: Path) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                if str(ws / "poetry") in (entry / "cmdline").read_text():
                    found.append(int(entry.name))
            except OSError:
                continue
    return found


def test_all_start_and_all_stop(ws: Path) -> None:
    code, out = _control(ws, "start")
    assert code == 0, out
    assert "Daemon started" in out and "Proposal worker started" in out
    assert "Audit sensors started" in out
    assert sorted(_processes(ws)) == sorted(
        _pid(ws, pid) for pid in (MAIN, WORKER, SENSORS)
    )
    code, out = _control(ws, "status")
    assert out.count("RUNNING") == 3
    code, out = _control(ws, "stop")
    assert code == 0, out
    assert _processes(ws) == []
    assert list((ws / "var/run").glob("*.pid")) == []


def test_status_says_that_work_is_paused_and_how_to_resume(ws: Path) -> None:
    # Running is not working: after a change to src/ the workers wait (ADR-030).
    notice = "CORE's work is PAUSED: why. To resume, run: make daemon-restart"
    code, out = _control(ws, "status", FAKE_PAUSED=notice)
    assert code == 0 and "PAUSED" not in out, "nothing runs, so nothing is paused"
    assert _control(ws, "start")[0] == 0
    code, out = _control(ws, "status", FAKE_PAUSED=notice)
    assert code == 0 and out.count("RUNNING") == 3 and notice in out
    code, out = _control(ws, "status")
    assert code == 0 and "aused" not in out
    code, out = _control(ws, "status", FAKE_PAUSED_FAILS="1")
    assert code == 0 and "Could not check whether CORE's work is paused" in out


def test_a_pid_file_with_only_a_pid_still_counts(ws: Path) -> None:
    # A daemon started by an older version wrote no identity.
    assert _control(ws, "start")[0] == 0
    (ws / MAIN).write_text(f"{_pid(ws, MAIN)}\n")
    assert _control(ws, "status")[1].count("RUNNING") == 3


@pytest.mark.parametrize(
    ("fails", "title"),
    [
        ("worker", "Proposal worker"),
        ("daemon", "Daemon"),
        ("sensors", "Audit sensors"),
    ],
)
def test_one_that_does_not_start_is_said_and_fails(
    ws: Path, fails: str, title: str
) -> None:
    code, out = _control(ws, "start", FAKE_FAILS=fails)
    assert code != 0
    assert f"{title} failed to start" in out and "no worker could be loaded" in out
    assert "did NOT start" in out
    assert _processes(ws) == [], "another one was left running"


def test_one_that_never_gets_ready_is_not_reported_as_started(ws: Path) -> None:
    code, out = _control(ws, "start", FAKE_HANGS="worker", CORE_DAEMON_START_WAIT="2")
    assert code != 0 and "not ready after 2 s" in out
    assert _processes(ws) == []


def test_a_second_start_starts_only_what_is_missing(ws: Path) -> None:
    assert _control(ws, "start")[0] == 0
    main, worker = (_pid(ws, p) for p in (MAIN, WORKER))
    os.kill(worker, 9)
    code, out = _control(ws, "start")
    assert code == 0 and f"Daemon already running (PID {main})" in out
    assert "Proposal worker started" in out
    assert len(_processes(ws)) == 3


def test_a_stale_pid_never_hits_another_program(ws: Path) -> None:
    (ws / "var/run").mkdir(parents=True)
    other = subprocess.Popen(["sleep", "30"])
    try:
        (ws / MAIN).write_text(f"{other.pid}\n")
        code, out = _control(ws, "stop")
        assert code == 0 and "Daemon not running" in out
        assert other.poll() is None
    finally:
        other.kill()
        other.wait()


def test_a_process_that_is_gone_is_no_error_message(ws: Path) -> None:
    gone = subprocess.Popen(["true"])
    gone.wait()
    (ws / "var/run").mkdir(parents=True)
    (ws / MAIN).write_text(f"{gone.pid}\n")
    code, out = _control(ws, "status")
    assert code == 0 and out.count("STOPPED") == 3
    assert "/proc/" not in out, out


def test_make_and_the_bare_scripts_use_it() -> None:
    make = (ROOT / "Makefile").read_text()
    for verb in ("start", "stop", "status"):
        assert f"@$(DAEMON_CONTROL) {verb}\n" in make
    installer = (ROOT / "install-core.sh").read_text()
    start = installer.split("<<'STARTEOF'")[1].split("STARTEOF\n")[0]
    stop = installer.split("<<'STOPEOF'")[1].split("STOPEOF\n")[0]
    failed = start.index(
        "if ! CORE_DAEMON_LOG_DIR=var/logs infra/scripts/core-daemon.sh start"
    )
    assert failed < start.index("exit 1") < start.index("CORE is running.")
    assert "infra/scripts/core-daemon.sh stop" in stop
