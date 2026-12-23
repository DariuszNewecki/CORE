"""#1632: a normal install runs every audit sensor in one process."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
import typer
import yaml

from cli.commands import daemon


WORKERS = Path(__file__).resolve().parents[2] / ".intent/workers"


def test_every_audit_sensor_is_hosted_and_nothing_else() -> None:
    """The process picks its workers by file name; the class says what they are."""
    declared = {p.stem: yaml.safe_load(p.read_text()) for p in WORKERS.glob("*.yaml")}
    sensors = {
        stem
        for stem, law in declared.items()
        if law["implementation"]["class"] == "AuditViolationSensor"
        and law["metadata"]["status"] == "active"
    }
    hosted = {
        p.stem
        for p in WORKERS.glob("audit_sensor_*.yaml")
        if daemon.discovery_decision(declared[p.stem], only=p.stem)[0]
        == daemon.DISCOVERY_HOST
    }
    assert sensors and hosted == sensors


def test_it_has_its_own_pid_file(tmp_path: Path) -> None:
    pid = daemon._pid_file_for(None, tmp_path, sensors=True)
    assert pid == Path("var/run/core-daemon-sensors.pid")


async def test_only_and_sensors_exclude_each_other() -> None:
    with pytest.raises(typer.BadParameter):
        await daemon.start.__wrapped__(only="db_sync_worker", sensors=True)


async def test_the_sensors_take_turns() -> None:
    running = most = cycles = 0

    class _Sensor:
        async def start(self) -> None:
            nonlocal running, most, cycles
            running += 1
            most = max(most, running)
            await asyncio.sleep(0.01)
            running -= 1
            cycles += 1

    turn = asyncio.Lock()
    with patch.object(daemon, "_CFG", daemon._CFG.__class__(startup_jitter_cap_sec=0)):
        loops = [
            asyncio.create_task(daemon._run_one_shot_loop(_Sensor(), name, 60, turn))
            for name in ("a", "b", "c")
        ]
        await asyncio.sleep(0.2)
        for loop in loops:
            loop.cancel()
        await asyncio.gather(*loops, return_exceptions=True)
    assert (cycles, most) == (3, 1)
