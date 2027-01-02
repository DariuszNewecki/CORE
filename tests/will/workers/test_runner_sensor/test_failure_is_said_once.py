"""A failing test is one finding, however often it runs (#1782), on a database."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import text

from body.services.service_registry import service_registry
from shared.infrastructure.database.session_manager import get_session
from will.workers import test_runner_sensor as runner_module
from will.workers.test_coverage_sensor import TestCoverageSensor


pytestmark = pytest.mark.integration

_SOURCE = "src/body/example.py"
_TEST = "tests/body/example/test_generated.py"
_SUBJECT = f"python::test.runner.failure::{_TEST}::{_TEST}::test_a"


class _Runner:
    """What pytest says about the test file."""

    answer: dict[str, Any]

    def __init__(self, *_: Any) -> None: ...

    async def run_tests(self, _: list[str]) -> dict[str, Any]:
        return self.answer


_FAILS = {"exit_code": 1, "output": f"FAILED {_TEST}::test_a - assert 0"}
_OTHER_FAILS = {"exit_code": 1, "output": f"FAILED {_TEST}::test_b - assert 0"}
_PASSES = {"exit_code": 0, "output": "", "passed": 1}


@pytest.fixture
async def sensor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    service_registry.prime(get_session)
    worker = runner_module.TestRunnerSensor()
    worker._repo_root = tmp_path
    for name in (_SOURCE, _TEST):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("")
    monkeypatch.setattr(runner_module, "source_to_test_path", lambda *_: _TEST)
    monkeypatch.setattr(runner_module, "uncovered_source_files", lambda *_: [])
    async with get_session() as session:
        for w in (worker, TestCoverageSensor()):
            await session.execute(
                text(
                    "INSERT INTO core.worker_registry"
                    " (worker_uuid, worker_name, worker_class, phase)"
                    " VALUES (:w, 'failure test', 'sensing', 'audit')"
                    " ON CONFLICT (worker_uuid) DO NOTHING"
                ),
                {"w": w.worker_uuid},
            )
        await session.commit()
    with patch("will.phases.canary.pytest_runner.PytestRunner", _Runner):
        yield worker


async def _run(worker: Any, answer: dict[str, Any]) -> None:
    _Runner.answer = answer
    await TestCoverageSensor().post_artifact_finding(
        artifact_type="python",
        sub_namespace="test.coverage",
        identity_key_value=_SOURCE,
        payload={"source_file": _SOURCE},
    )
    await worker.run()


async def _statuses(subject: str = _SUBJECT) -> list[str]:
    async with get_session() as session:
        rows = await session.scalars(
            text(
                "SELECT status FROM core.blackboard_entries"
                " WHERE subject = :s AND entry_type = 'finding' ORDER BY created_at"
            ),
            {"s": subject},
        )
        return list(rows)


async def _set_status(status: str, mechanism: str) -> None:
    async with get_session() as session:
        await session.execute(
            text(
                "UPDATE core.blackboard_entries"
                " SET status = :st, resolution_mechanism = :m WHERE subject = :s"
            ),
            {"s": _SUBJECT, "st": status, "m": mechanism},
        )
        await session.commit()


async def test_a_second_run_adds_no_row_while_the_governor_has_it(sensor: Any) -> None:
    await _run(sensor, _FAILS)
    assert await _statuses() == ["open"]
    await _set_status("indeterminate", "human")
    await _run(sensor, _FAILS)
    await _run(sensor, _FAILS)
    assert await _statuses() == ["indeterminate"]


@pytest.mark.parametrize("answer", [_PASSES, _OTHER_FAILS])
async def test_it_leaves_the_inbox_when_a_run_no_longer_has_it(
    sensor: Any, answer: dict[str, Any]
) -> None:
    await _run(sensor, _FAILS)
    await _set_status("indeterminate", "human")
    await _run(sensor, answer)
    assert await _statuses() == ["resolved"]


async def test_the_recheck_after_a_repair_knows_the_test_by_its_whole_name(
    sensor: Any,
) -> None:
    """It compared the file path with the test name, never found it, and closed
    a test that still fails."""
    await _run(sensor, _FAILS)
    await _set_status("awaiting_reaudit", "reaudit")
    _Runner.answer = _FAILS
    await sensor.run()
    assert await _statuses() == ["open"]

    await _set_status("awaiting_reaudit", "reaudit")
    _Runner.answer = _PASSES
    await sensor.run()
    assert await _statuses() == ["resolved"]
