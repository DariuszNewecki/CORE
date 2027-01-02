"""The ai rules have a sensor of their own, and a hard-coded role gets repaired.

On a database, with the declared worker, CORE's own law and a trial file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text

from body.services.service_registry import service_registry
from mind.governance.audit_context import AuditorContext
from shared.infrastructure.database.session_manager import get_session
from will.workers import audit_violation_sensor
from will.workers.audit_violation_sensor import AuditViolationSensor
from will.workers.violation_executor import ViolationExecutorWorker


pytestmark = pytest.mark.integration

_FILE = "src/will/trial.py"
_RULE = "ai.cognitive_role.no_hardcoded_string"
_SUBJECT = f"python::{_RULE}::{_FILE}"


@pytest.fixture
async def workers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    service_registry.prime(get_session)
    (tmp_path / _FILE).parent.mkdir(parents=True)
    (tmp_path / _FILE).write_text(
        "async def ask(service):\n"
        '    return await service.aget_client_for_role("Coder")\n'
    )
    context = MagicMock()
    context.registry = service_registry
    context.auditor_context = AuditorContext(tmp_path, stateless=True)
    commit = MagicMock()
    commit.as_payload.return_value = {}
    monkeypatch.setattr(
        audit_violation_sensor,
        "check_audited_commit",
        AsyncMock(return_value=(commit, 0)),
    )
    sensor = AuditViolationSensor(
        core_context=context,
        declaration_name="audit_sensor_ai",
        rule_namespace="ai",
        dry_run=False,
    )
    executor = ViolationExecutorWorker(context)
    async with get_session() as session:
        for worker in (sensor, executor):
            await session.execute(
                text(
                    "INSERT INTO core.worker_registry"
                    " (worker_uuid, worker_name, worker_class, phase)"
                    " VALUES (:w, 'ai sensor test', 'sensing', 'audit')"
                    " ON CONFLICT (worker_uuid) DO NOTHING"
                ),
                {"w": worker.worker_uuid},
            )
        await session.commit()
    return sensor, executor


async def _finding() -> Any:
    async with get_session() as session:
        return (
            await session.execute(
                text(
                    "SELECT status, resolution_mechanism"
                    " FROM core.blackboard_entries WHERE subject = :s"
                ),
                {"s": _SUBJECT},
            )
        ).one()


async def test_a_hard_coded_role_is_found_and_goes_to_the_repair(workers: Any) -> None:
    sensor, executor = workers
    await sensor.run()
    assert (await _finding()).status == "open"

    with patch("will.remediation.RemediationCeremony") as ceremony:
        ceremony.return_value.process_file = AsyncMock(return_value=True)
        await executor.run()
    assert ceremony.call_args.kwargs["target_rule"] == _RULE
    file_path, findings = ceremony.return_value.process_file.await_args.args
    assert file_path == _FILE
    assert [f["subject"] for f in findings] == [_SUBJECT]


async def test_when_the_repair_keeps_failing_the_governor_gets_it(workers: Any) -> None:
    sensor, executor = workers
    await sensor.run()
    with patch(
        "will.remediation.finding_state.query_file_attempt_count",
        AsyncMock(return_value=99),
    ):
        await executor.run()
    assert tuple(await _finding()) == ("indeterminate", "human")
