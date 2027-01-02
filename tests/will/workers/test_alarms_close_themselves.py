"""An alarm closes when a later run sees its cause gone (#1783), on a database."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text

from body.services.service_registry import service_registry
from shared.action_types import ActionResult
from shared.infrastructure.database.session_manager import get_session
from will.autonomy.alarms import failure_reasons
from will.workers import proposal_consumer_worker as consumer
from will.workers.llm_partition_archiver import LlmPartitionArchiverWorker
from will.workers.llm_partition_maintainer import LlmPartitionMaintainerWorker


pytestmark = pytest.mark.integration

_PARTITIONS = [
    (LlmPartitionArchiverWorker, "log.partition_archival"),
    (LlmPartitionMaintainerWorker, "log.partition_maintenance"),
]


async def _register(worker: Any) -> Any:
    service_registry.prime(get_session)
    async with get_session() as session:
        await session.execute(
            text(
                "INSERT INTO core.worker_registry"
                " (worker_uuid, worker_name, worker_class, phase)"
                " VALUES (:w, 'alarm test', 'governance', 'execution')"
                " ON CONFLICT (worker_uuid) DO NOTHING"
            ),
            {"w": worker.worker_uuid},
        )
        await session.commit()
    return worker


async def _run(worker: Any, ok: bool, data: dict[str, Any]) -> None:
    result = ActionResult(action_id="a", ok=ok, data=data, duration_sec=0.0)
    with patch("body.atomic.executor.ActionExecutor") as executor:
        executor.return_value.execute = AsyncMock(return_value=result)
        await worker.run()


async def _rows(subject: str) -> list[Any]:
    async with get_session() as session:
        found = await session.execute(
            text(
                "SELECT id::text, status, payload FROM core.blackboard_entries"
                " WHERE subject = :s ORDER BY created_at"
            ),
            {"s": subject},
        )
        return list(found.fetchall())


@pytest.mark.parametrize(("cls", "subject"), _PARTITIONS)
async def test_a_later_run_that_succeeds_closes_it(cls: Any, subject: str) -> None:
    worker = await _register(cls(MagicMock()))
    refused = {"error": "Authorization failed", "details": "no approval"}
    await _run(worker, False, refused)
    await _run(worker, False, refused)
    [alarm] = await _rows(f"{subject}.failed")
    assert alarm.status == "open"
    assert alarm.payload["errors"] == ["Authorization failed: no approval"]

    await _run(worker, True, {})
    [alarm] = await _rows(f"{subject}.failed")
    [report] = await _rows(f"{subject}.complete")
    assert alarm.status == "resolved"
    assert alarm.payload["resolution"]["evidence"] == {"run_report_id": report.id}


def test_a_failure_says_why() -> None:
    assert failure_reasons({"errors": ["p1: denied"]}) == ["p1: denied"]
    assert failure_reasons({"errors": [], "error": "x", "detail": "y"}) == ["x: y"]
    assert failure_reasons({"n": 1}) == [
        "the action failed and gave no reason; it returned {'n': 1}"
    ]


async def test_the_spend_cap_alarm_closes_when_tests_may_run_again() -> None:
    worker = await _register(consumer.ProposalConsumerWorker(MagicMock()))
    await consumer._post_spend_cap_reached(worker, "USD 5 of 5")
    async with get_session() as session:
        subject = await session.scalar(
            text(
                "SELECT subject FROM core.blackboard_entries"
                " WHERE subject LIKE 'test_generation.daily_spend_cap_reached::%'"
            )
        )
    await consumer._close_spend_cap_alarms()
    [alarm] = await _rows(subject)
    assert alarm.status == "resolved"


async def test_could_not_look_closes_when_the_sensor_looks_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from shared.infrastructure.intent.test_coverage_paths import InstrumentUnavailable
    from will.workers import test_coverage_sensor as coverage
    from will.workers import test_runner_sensor as runner

    def _broken(*_: Any) -> list[str]:
        raise InstrumentUnavailable("no source root")

    sensors = [coverage.TestCoverageSensor(), runner.TestRunnerSensor()]
    for scan, status in ((_broken, "indeterminate"), (lambda *_: [], "resolved")):
        for module, sensor in zip((coverage, runner), sensors, strict=True):
            monkeypatch.setattr(module, "uncovered_source_files", scan)
            await (await _register(sensor)).run()
        for subject in (coverage._UNAVAILABLE, runner._MISSING_DRAIN_UNAVAILABLE):
            assert [r.status for r in await _rows(subject)] == [status]
