# tests/will/workers/test_coverage_sensor/test_handed_on_once.py
"""A file without complete tests is handed on once, not every ten minutes (#1787).

Both test sensors run as in production, on a database; only the scan and the
pytest run are made up.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from body.services.blackboard_service import BlackboardService
from body.services.service_registry import service_registry
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.intent.test_coverage_paths import source_to_test_path
from will.phases.canary.pytest_runner import PytestRunner
from will.workers import test_coverage_sensor as coverage_module
from will.workers import test_runner_sensor as runner_module


pytestmark = pytest.mark.integration


class _Pair:
    """The two test sensors, on one source file of a temporary repository."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
        self.source = f"src/body/handed_on_{uuid.uuid4().hex[:8]}.py"
        self.test = source_to_test_path(self.source)
        self._root = root
        self.write(self.source, "def add(a, b):\n    return a + b\n")
        self.coverage = coverage_module.TestCoverageSensor()
        self.runner = runner_module.TestRunnerSensor()
        self.coverage._repo_root = self.runner._repo_root = root
        monkeypatch.setattr(
            coverage_module, "uncovered_source_files", lambda *_: [self.source]
        )
        monkeypatch.setattr(
            runner_module, "uncovered_source_files", lambda *_: [self.source]
        )
        self.pytest = AsyncMock(return_value={"exit_code": 0, "passed": 1})
        monkeypatch.setattr(PytestRunner, "run_tests", self.pytest)

    def write(self, rel: str, content: str) -> None:
        path = self._root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    async def register(self) -> None:
        async with get_session() as session:
            for worker in (self.coverage, self.runner):
                await session.execute(
                    text(
                        "INSERT INTO core.worker_registry"
                        " (worker_uuid, worker_name, worker_class, phase)"
                        " SELECT :w, 'handed on once test', 'sensing', 'audit'"
                        " WHERE NOT EXISTS (SELECT 1 FROM core.worker_registry"
                        "                   WHERE worker_uuid = :w)"
                    ),
                    {"w": worker.worker_uuid},
                )
            await session.commit()

    async def cycle(self) -> None:
        await self.coverage.run()
        await self.runner.run()

    async def handed_on(self) -> int:
        return len(await self.rows(f"python::test.coverage::{self.source}"))

    async def rows(self, subject: str) -> list[Any]:
        async with get_session() as session:
            found = await session.execute(
                text(
                    "SELECT id::text, status FROM core.blackboard_entries"
                    " WHERE subject LIKE :s AND entry_type = 'finding'"
                ),
                {"s": f"{subject}%"},
            )
            return list(found.fetchall())


@pytest.fixture
async def pair(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Pair:
    service_registry.prime(get_session)
    made = _Pair(monkeypatch, tmp_path)
    await made.register()
    return made


async def test_a_second_scan_of_a_file_without_tests_adds_no_finding(
    pair: _Pair,
) -> None:
    await pair.cycle()
    assert len(await pair.rows(f"python::test.runner.missing::{pair.source}")) == 1
    await pair.cycle()
    await pair.cycle()
    assert await pair.handed_on() == 1


async def test_a_file_whose_missing_test_waits_for_the_governor_is_not_handed_on(
    pair: _Pair,
) -> None:
    await pair.cycle()
    [missing] = await pair.rows(f"python::test.runner.missing::{pair.source}")
    await BlackboardService().mark_indeterminate([missing.id])
    await pair.cycle()
    assert await pair.handed_on() == 1


async def test_a_changed_test_file_is_still_run(pair: _Pair) -> None:
    pair.write(pair.test, "def test_one():\n    assert True\n")
    await pair.cycle()
    await pair.cycle()
    assert pair.pytest.await_count == 1

    pair.write(pair.test, "def test_one():\n    assert False\n")
    await pair.cycle()
    assert pair.pytest.await_count == 2


async def test_a_test_file_is_run_again_when_its_source_changed(pair: _Pair) -> None:
    pair.write(pair.test, "def test_one():\n    assert True\n")
    await pair.cycle()
    pair.write(pair.source, "def add(a, b):\n    return a - b\n")
    await pair.cycle()
    assert pair.pytest.await_count == 2


async def test_a_failing_test_file_is_not_run_again_while_its_failure_stands(
    pair: _Pair,
) -> None:
    pair.write(pair.test, "def test_one():\n    assert False\n")
    pair.pytest.return_value = {
        "exit_code": 1,
        "output": f"FAILED {pair.test}::test_one - assert False",
    }
    await pair.cycle()
    await pair.cycle()
    assert pair.pytest.await_count == 1
    assert len(await pair.rows(f"python::test.runner.failure::{pair.test}")) == 1


async def test_a_file_is_handed_on_again_when_its_answer_was_closed(
    pair: _Pair,
) -> None:
    await pair.cycle()
    [missing] = await pair.rows(f"python::test.runner.missing::{pair.source}")
    await BlackboardService().resolve_entries([missing.id])
    await pair.cycle()
    assert await pair.handed_on() == 2
