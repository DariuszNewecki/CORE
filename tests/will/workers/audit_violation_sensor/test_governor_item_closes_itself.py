"""An item that waits for the governor closes when its own cause is gone."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text

from body.services.blackboard_service import BlackboardService
from body.services.service_registry import service_registry
from shared.infrastructure.database.session_manager import get_session
from will.audit_violation.drain import drain_cleared_findings
from will.audit_violation.filter import finding_identity
from will.workers.audit_violation_sensor import AuditViolationSensor


RULE = "architecture.intent.excludes_exempt_something"
MAPPINGS = ".intent/enforcement/mappings"


def _violation(message: str, **other: Any) -> dict[str, Any]:
    return {
        "rule_id": RULE,
        "file_path": MAPPINGS,
        "message": message,
        "severity": "warning",
        "evidence_class": "proven",
        **other,
    }


ONE = _violation("exclude entry 'src/one.py' matches no file")
TWO = _violation("exclude entry 'src/two.py' matches no file")


def test_each_violation_on_one_path_is_its_own_finding() -> None:
    assert finding_identity(ONE) != finding_identity(TWO)
    assert finding_identity(ONE).startswith(f"{MAPPINGS}::")


def test_a_moved_line_is_the_same_finding() -> None:
    assert finding_identity(_violation("Line 4: bad")) == finding_identity(
        _violation("Line 19: bad")
    )


@pytest.mark.parametrize(
    "other", [{"file_path": "src/a.py"}, {"evidence_class": "judged"}]
)
def test_python_files_and_ai_judgements_go_by_path(other: dict[str, Any]) -> None:
    violation = _violation("anything", **other)
    assert finding_identity(violation) == violation["file_path"]


# --- on the database --------------------------------------------------------


@pytest.fixture
async def sensor() -> Any:
    service_registry.prime(get_session)
    worker = AuditViolationSensor(
        core_context=SimpleNamespace(
            registry=SimpleNamespace(
                get_blackboard_service=AsyncMock(return_value=BlackboardService())
            )
        ),
        declaration_name="audit_sensor_architecture",
        rule_namespace="architecture",
    )
    async with get_session() as session:
        await session.execute(
            text(
                "INSERT INTO core.worker_registry"
                " (worker_uuid, worker_name, worker_class, phase)"
                " VALUES (:w, 'audit test', 'sensing', 'audit')"
                " ON CONFLICT (worker_uuid) DO NOTHING"
            ),
            {"w": str(uuid.UUID(str(worker._worker_uuid)))},
        )
        await session.commit()
    return worker


async def _round(sensor: Any, *violations: dict[str, Any]) -> None:
    """What one round of the sensor does with what the audit found."""
    await drain_cleared_findings(
        BlackboardService(),
        artifact_type_id="python",
        rule_namespace="architecture",
        current_violations=list(violations),
    )
    await sensor._delegate_non_remediable(list(violations), "python")


async def _items() -> dict[str, list[str]]:
    """message -> status of each row."""
    async with get_session() as session:
        rows = await session.execute(
            text(
                "SELECT payload->>'message', status FROM core.blackboard_entries"
                " WHERE entry_type = 'finding' AND subject LIKE :s"
            ),
            {"s": f"python::{RULE}::%"},
        )
        found: dict[str, list[str]] = {}
        for message, status in rows:
            found.setdefault(message, []).append(status)
        return found


@pytest.mark.integration
async def test_the_solved_one_closes_and_the_other_stays(sensor: Any) -> None:
    await _round(sensor, ONE, TWO)
    await _round(sensor, TWO)
    await _round(sensor, TWO)
    assert await _items() == {
        ONE["message"]: ["resolved"],
        TWO["message"]: ["indeterminate"],
    }


@pytest.mark.integration
async def test_items_of_an_older_release_close_too(sensor: Any) -> None:
    """Live, 11 October: two rows under the one subject of the whole folder."""
    for violation in (ONE, TWO):
        entry_id = await sensor.post_artifact_finding(
            artifact_type="python",
            sub_namespace=RULE,
            identity_key_value=MAPPINGS,
            payload={"rule": RULE, "message": f"old: {violation['message']}"},
        )
        await BlackboardService().escalate_finding_to_governor(
            str(entry_id), {"delegation": {"reason": "no_autonomous_remediator"}}
        )
    await _round(sensor, TWO)
    assert await _items() == {
        f"old: {ONE['message']}": ["resolved"],
        f"old: {TWO['message']}": ["resolved"],
        TWO["message"]: ["indeterminate"],
    }
