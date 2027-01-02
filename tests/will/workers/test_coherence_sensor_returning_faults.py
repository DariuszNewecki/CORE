# tests/will/workers/test_coherence_sensor_returning_faults.py
"""The coherence sensor sees a finding that comes back (ADR-027), on a database.

The findings are posted by the sensors that post them in production, through
``BlackboardPublisher``: only what those sensors look at is made up. A mocked
database answer hid for months that no poster wrote the field the query used.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import text

from body.services.blackboard_service import BlackboardService
from body.services.consequence_log_service import ConsequenceLogService
from body.services.service_registry import service_registry
from shared.infrastructure.database.session_manager import get_session
from will.workers import (
    audit_violation_sensor,
    coherence_sensor,
)
from will.workers import (
    test_coverage_sensor as coverage_module,
)
from will.workers import (
    test_runner_sensor as runner_module,
)
from will.workers.audit_violation_sensor import AuditViolationSensor
from will.workers.coherence_sensor import CoherenceSensorWorker


pytestmark = pytest.mark.integration

_ROOT = Path(__file__).resolve().parents[3]
_RULE = "architecture.boundary.settings_access"
_FILE = "src/body/example.py"
_VIOLATION = f"python::{_RULE}::{_FILE}"
_MISSING = f"python::test.runner.missing::{_FILE}"
_COMMIT = "b" * 40


class _Git:
    """When a repair reached the code the sensors look at."""

    arrived: datetime | None

    def __init__(self, *_: Any) -> None: ...

    def arrivals(self, since: datetime) -> dict[str, datetime]:
        return {_COMMIT: self.arrived} if self.arrived else {}


class _Case:
    """Drives the real sensors and reads what the coherence sensor posted."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self._patch = monkeypatch
        self._tmp = tmp_path
        self.coherence = CoherenceSensorWorker(declaration_name="coherence_sensor")
        context = MagicMock()
        context.auditor_context.repo_path = _ROOT
        context.registry = service_registry
        self.audit = AuditViolationSensor(
            core_context=context,
            declaration_name="audit_sensor_architecture",
            rule_namespace="architecture",
            dry_run=False,
        )
        self.coverage = coverage_module.TestCoverageSensor()
        self.runner = runner_module.TestRunnerSensor()
        self.runner._repo_root = tmp_path
        commit = MagicMock()
        commit.as_payload.return_value = {}
        patch = monkeypatch.setattr
        patch(
            audit_violation_sensor,
            "check_audited_commit",
            AsyncMock(return_value=(commit, 0)),
        )
        patch(
            audit_violation_sensor,
            "drain_cleared_findings",
            AsyncMock(return_value=None),
        )
        patch(
            audit_violation_sensor,
            "normalize_audit_findings",
            AsyncMock(
                return_value=[
                    {
                        "rule_id": _RULE,
                        "file_path": _FILE,
                        "line_number": 3,
                        "message": "reads settings",
                        "severity": "block",
                    }
                ]
            ),
        )
        patch(coverage_module, "uncovered_source_files", lambda *_: [_FILE])
        patch(runner_module, "uncovered_source_files", lambda *_: [_FILE])
        patch(coherence_sensor, "GitService", _Git, raising=False)

    async def register(self) -> None:
        async with get_session() as session:
            for worker in (self.coherence, self.audit, self.coverage, self.runner):
                await session.execute(
                    text(
                        "INSERT INTO core.worker_registry"
                        " (worker_uuid, worker_name, worker_class, phase)"
                        " SELECT :w, 'returning fault test', 'sensing', 'audit'"
                        " WHERE NOT EXISTS (SELECT 1 FROM core.worker_registry"
                        "                   WHERE worker_uuid = :w)"
                    ),
                    {"w": worker.worker_uuid},
                )
            await session.commit()

    async def rows(self, subject: str) -> list[Any]:
        async with get_session() as session:
            found = await session.execute(
                text(
                    "SELECT id::text, status, payload FROM core.blackboard_entries"
                    " WHERE subject LIKE :s AND entry_type = 'finding'"
                    " ORDER BY created_at"
                ),
                {"s": subject},
            )
            return list(found.fetchall())

    async def post_violation(self) -> str:
        await self.audit.run()
        return str((await self.rows(_VIOLATION))[-1].id)

    async def post_missing_test(self) -> str:
        """Both test sensors run: the one hands on, the other says it is missing."""
        await self.coverage.run()
        await self.runner.run()
        return str((await self.rows(_MISSING))[-1].id)

    async def close(self, entry_id: str) -> None:
        assert await BlackboardService().resolve_entries([entry_id]) == 1

    async def repair(self, entry_id: str) -> str:
        """A proposal repaired *entry_id*: the finding is closed, the record kept."""
        proposal_id = str(uuid.uuid4())
        async with get_session() as session:
            await session.execute(
                text(
                    "INSERT INTO core.autonomous_proposals"
                    " (proposal_id, goal, status, actions, approval_authority)"
                    " VALUES (:p, 'repair', 'completed', '[]'::jsonb,"
                    "         'principal.governor')"
                ),
                {"p": proposal_id},
            )
            await session.commit()
        await self.close(entry_id)
        await ConsequenceLogService().record(
            proposal_id, "a" * 40, _COMMIT, [{"path": _FILE}], [entry_id], [_RULE]
        )
        return proposal_id

    async def look(self) -> list[Any]:
        """One cycle of the coherence sensor; its findings so far."""
        await self.coherence.run()
        return await self.rows("python::coherence.incoherence::%")

    async def report(self) -> dict[str, Any]:
        async with get_session() as session:
            return dict(
                (
                    await session.execute(
                        text(
                            "SELECT payload FROM core.blackboard_entries"
                            " WHERE subject = 'coherence_sensor.run.complete'"
                            " ORDER BY created_at DESC LIMIT 1"
                        )
                    )
                ).scalar_one()
            )


@pytest.fixture
async def case(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncGenerator[_Case, None]:
    service_registry.prime(get_session)
    monkeypatch.setattr(_Git, "arrived", datetime.now(UTC), raising=False)
    driver = _Case(monkeypatch, tmp_path)
    await driver.register()
    yield driver


async def test_repaired_came_back_and_still_open(case: _Case) -> None:
    proposal_id = await case.repair(await case.post_violation())
    await case.post_violation()

    [found] = await case.look()
    assert found.status == "open"
    assert found.payload["cases"] == ["returned_after_repair"]
    assert found.payload["returning_subject"] == _VIOLATION
    assert found.payload["rule"] == _RULE
    assert found.payload["file_path"] == _FILE
    assert found.payload["times_returned"] == 1
    assert found.payload["proposal_id"] == proposal_id


async def test_a_repair_counts_from_its_arrival_not_from_its_record(
    case: _Case,
) -> None:
    """Most repairs wait for delivery longer than the two hours."""
    entry_id = await case.post_violation()
    await case.repair(entry_id)
    async with get_session() as session:
        await session.execute(
            text(
                "UPDATE core.proposal_consequences"
                " SET recorded_at = now() - interval '9 hours'"
                " WHERE findings_resolved ? :i"
            ),
            {"i": entry_id},
        )
        await session.commit()
    await case.post_violation()

    [found] = await case.look()
    assert found.payload["cases"] == ["returned_after_repair"]


async def test_repaired_came_back_and_closed_again(case: _Case) -> None:
    await case.repair(await case.post_violation())
    await case.close(await case.post_violation())

    [found] = await case.look()
    assert found.payload["cases"] == ["returned_after_repair"]


async def test_opened_and_closed_three_times_without_a_proposal(case: _Case) -> None:
    for _ in range(2):
        await case.close(await case.post_violation())
    assert await case.look() == []

    await case.close(await case.post_violation())
    [found] = await case.look()
    assert found.payload["cases"] == ["keeps_returning"]
    assert found.payload["times_returned"] == 2  # opened three times
    assert found.payload["proposal_id"] is None
    assert found.payload["first_returned_at"] < found.payload["last_returned_at"]


async def test_a_test_finding_from_before_it_had_a_rule(case: _Case) -> None:
    """Rows that hold only source_file and test_file, as on live until now."""
    for _ in range(3):
        entry_id = await case.post_missing_test()
        async with get_session() as session:
            await session.execute(
                text(
                    "UPDATE core.blackboard_entries SET payload ="
                    " payload - 'rule' - 'file_path' WHERE id = CAST(:i AS uuid)"
                ),
                {"i": entry_id},
            )
            await session.commit()
        await case.close(entry_id)
    [found] = await case.look()
    assert found.payload["returning_subject"] == _MISSING
    assert found.payload["rule"] == "test.runner.missing"
    assert found.payload["file_path"] == _FILE


async def test_the_test_sensors_say_the_rule_and_the_file(case: _Case) -> None:
    await case.post_missing_test()
    [missing] = await case.rows(_MISSING)
    [handed_on] = await case.rows(f"python::test.coverage::{_FILE}")
    for finding, rule in (
        (missing, "test.runner.missing"),
        (handed_on, "test.coverage"),
    ):
        assert finding.payload["rule"] == rule
        assert finding.payload["file_path"] == finding.payload["source_file"] == _FILE
    assert missing.payload["test_file"]


async def test_work_handed_on_is_no_returning_fault(case: _Case) -> None:
    await case.post_missing_test()
    # Handed on again only when the test file changed (#1787): post it directly.
    for _ in range(4):
        await case.coverage.post_artifact_finding(
            "python",
            "test.coverage",
            _FILE,
            {"rule": "test.coverage", "file_path": _FILE, "source_file": _FILE},
        )
        await case.runner.run()
    handed_on = await case.rows(f"python::test.coverage::{_FILE}")
    assert [row.status for row in handed_on] == ["resolved"] * 5
    assert await case.look() == []


async def test_repaired_and_not_returned(case: _Case) -> None:
    await case.repair(await case.post_violation())
    assert await case.look() == []
    report = await case.report()
    assert report["repairs_looked_at"] == 1
    assert report["subjects_looked_at"] == 1
    assert report["returning"] == 0


async def test_a_test_that_waits_for_delivery_is_no_failed_repair(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_Git, "arrived", None)
    await case.repair(await case.post_missing_test())
    second = await case.post_missing_test()
    assert await case.look() == []
    assert (await case.report())["repairs_not_arrived"] == 1

    # Delivered after the finding came back: still no failed repair.
    monkeypatch.setattr(_Git, "arrived", datetime.now(UTC) + timedelta(minutes=1))
    assert await case.look() == []

    # Again and again is a returning fault, delivered or not.
    await case.close(second)
    await case.post_missing_test()
    [found] = await case.look()
    assert found.payload["cases"] == ["keeps_returning"]


async def test_a_second_look_without_a_new_return(case: _Case) -> None:
    await case.repair(await case.post_violation())
    entry_id = await case.post_violation()
    first = await case.look()
    assert await case.look() == first

    await case.close(entry_id)
    await case.post_violation()
    [found] = await case.look()
    assert found.id == first[0].id
    assert found.payload["times_returned"] == 2


async def test_a_failed_look_says_so_until_a_look_succeeds(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    unavailable = "coherence_sensor.instrument_unavailable"
    with monkeypatch.context() as broken:
        broken.setattr(
            coherence_sensor, "GitService", MagicMock(side_effect=OSError("x"))
        )
        await case.look()
        await case.look()
    [said] = await case.rows(unavailable)
    assert said.status == "indeterminate"
    assert said.payload["reason"] == "OSError: x"

    await case.look()
    [said] = await case.rows(unavailable)
    assert said.status == "resolved"


async def test_attempts_on_a_test_do_not_use_up_the_attempts_on_its_file(
    case: _Case,
) -> None:
    """violation_executor counts per file_path, which test findings now have."""
    entry_id = await case.post_missing_test()
    async with get_session() as session:
        await session.execute(
            text(
                "UPDATE core.blackboard_entries SET status = 'abandoned', payload ="
                " payload || '{\"remediation_attempt_count\": 3}'"
                " WHERE id = CAST(:i AS uuid)"
            ),
            {"i": entry_id},
        )
        await session.commit()
    service = BlackboardService()
    assert await service.query_max_attempt_count_by_file_path(_FILE) == 0
    assert await service.query_max_remediation_attempt_count(_FILE) == 3


async def _age(subject: str, hours: int) -> None:
    """Make every row of *subject*, and every repair, *hours* older."""
    async with get_session() as session:
        await session.execute(
            text(
                "UPDATE core.blackboard_entries SET created_at = created_at"
                " - make_interval(hours => :h) WHERE subject = :s"
            ),
            {"s": subject, "h": hours},
        )
        await session.execute(
            text(
                "UPDATE core.proposal_consequences SET recorded_at = recorded_at"
                " - make_interval(hours => :h)"
            ),
            {"h": hours},
        )
        await session.commit()


async def test_the_governor_reads_it_in_the_inbox(case: _Case) -> None:
    from will.autonomy.lane_service import LaneService

    proposal_id = await case.repair(await case.post_violation())
    await case.post_violation()
    [found] = await case.look()

    [item] = [
        i for i in await LaneService().list_governor_inbox(1000) if i["id"] == found.id
    ]
    assert item["for_lane"] is False
    assert item["payload"]["message"] == (
        f"{_RULE} in {_FILE} came back once."
        f" The repair in proposal {proposal_id} did not hold."
    )


async def test_it_stays_while_the_fault_is_there_and_closes_when_it_stays_away(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    await case.repair(await case.post_violation())
    fault = await case.post_violation()
    [entry] = await case.look()
    monkeypatch.setattr(_Git, "arrived", None)

    # Past the two hours of the first case, and past the 24 of the second.
    for hours in (3, 30):
        await _age(_VIOLATION, hours)
        assert [(r.id, r.status) for r in await case.look()] == [(entry.id, "open")]

    # Gone for more than 24 hours: the sensor closes it and says on what.
    await case.close(fault)
    [closed] = await case.look()
    assert closed.status == "resolved"
    assert closed.payload["resolution"]["evidence"]["returning_subject"] == _VIOLATION

    # A new return is a new entry.
    monkeypatch.setattr(_Git, "arrived", datetime.now(UTC))
    await case.repair(await case.post_violation())
    await case.post_violation()
    assert [r.status for r in await case.look()] == ["resolved", "open"]


async def test_closed_an_hour_ago_is_not_yet_gone(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    await case.repair(await case.post_violation())
    await case.close(await case.post_violation())
    await case.look()
    monkeypatch.setattr(_Git, "arrived", None)
    await _age(_VIOLATION, 3)
    assert [r.status for r in await case.look()] == ["open"]


async def test_the_governor_closes_it_while_the_fault_is_there(case: _Case) -> None:
    await case.repair(await case.post_violation())
    await case.post_violation()
    [entry] = await case.look()
    await BlackboardService().resolve_indeterminate_entry(
        entry.id,
        "known",
        resolved_by="governor",
        resolution_authority="principal.governor",
    )
    assert [r.status for r in await case.look()] == ["resolved"]


async def test_an_entry_from_before_the_inbox_reaches_it(case: _Case) -> None:
    await case.repair(await case.post_violation())
    await case.post_violation()
    [entry] = await case.look()
    async with get_session() as session:
        await session.execute(
            text(
                "UPDATE core.blackboard_entries SET resolution_mechanism = 'reaudit'"
                " WHERE id = CAST(:i AS uuid)"
            ),
            {"i": entry.id},
        )
        await session.commit()
    assert len(await case.look()) == 2
