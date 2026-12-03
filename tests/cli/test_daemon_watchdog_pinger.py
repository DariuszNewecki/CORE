"""#1483 — the systemd watchdog pinger pings at once, not one interval late.

On 2026-12-03 every CORE unit was killed by systemd's watchdog 2 minutes
after each start, for 35 minutes after a deploy: startup took about 90 s,
the pinger was created only after it and slept a full interval (60 s of a
120 s WatchdogSec) before its first ping, so the first ping came after the
deadline. The pinger now pings when it starts, and is started before the
startup work.
"""

from __future__ import annotations

import asyncio
import socket
from pathlib import Path

import pytest

from cli.commands import daemon as daemon_module
from cli.commands.daemon import _watchdog_pinger


@pytest.mark.asyncio
async def test_first_ping_is_sent_without_waiting_an_interval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    notify_path = tmp_path / "notify"
    receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    receiver.bind(str(notify_path))
    receiver.setblocking(False)
    # A 10-minute watchdog: the interval (300 s) is far longer than the test.
    monkeypatch.setenv("WATCHDOG_USEC", str(600 * 1_000_000))
    monkeypatch.setenv("NOTIFY_SOCKET", str(notify_path))

    task = asyncio.create_task(_watchdog_pinger())
    try:
        loop = asyncio.get_running_loop()
        data = await asyncio.wait_for(loop.sock_recv(receiver, 64), timeout=2.0)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        receiver.close()

    assert data == b"WATCHDOG=1"


def test_pinger_is_started_before_the_startup_work() -> None:
    source = Path(daemon_module.__file__).read_text(encoding="utf-8")
    body = source[source.index("async def _run_daemon_locked(") :]
    pinger_at = body.index("_watchdog_pinger(), name=")
    for startup_step in (
        "run_startup_schema_gate(",
        "get_qdrant_service()",
        "get_auditor_context()",
    ):
        assert pinger_at < body.index(startup_step), startup_step
