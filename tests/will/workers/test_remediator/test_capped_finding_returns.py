"""A missing test whose tries were not used up goes back to the test writer."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text

from body.services.blackboard_service import BlackboardService
from body.services.service_registry import service_registry
from cli.resources.runtime.status import _inbox_lines
from shared.infrastructure.database.session_manager import get_session
from will.workers.test_remediator._operations import _reopen_uncapped_findings


SOURCE = "src/shared/utils/capped_example.py"
SUBJECT = f"python::test.runner.missing::{SOURCE}"
NOT_ASKED = "PromptModel 'x': missing required inputs: ['used_code']"
ASKED = "the test failed"


def test_the_inbox_line_says_the_writer_gave_up() -> None:
    lines = _inbox_lines(
        [
            {
                "subject": SUBJECT,
                "for_lane": True,
                "payload": {
                    "delegation": {
                        "reason": "failure_cap_delegated",
                        "attempt_count": 3,
                        "attempted_actions": "flow.build_test_for_symbol",
                        "detail": ASKED,
                    }
                },
            }
        ]
    )
    shown = "\n".join(lines)
    assert "Could not solve (3 tries)" in shown
    assert f"Last reason: {ASKED}" in shown


# --- on the database --------------------------------------------------------


async def _delegated(error: str) -> str:
    """Three failed runs for one symbol, and its finding with the governor."""
    service_registry.prime(get_session)
    worker = str(uuid.uuid4())
    step = {"data": {"step_ref": "generate.test_snippet", "error": error}}
    results = {"flow.build_test_for_symbol": {"data": {"steps": [step]}}}
    async with get_session() as session:
        await session.execute(
            text(
                "INSERT INTO core.worker_registry"
                " (worker_uuid, worker_name, worker_class, phase)"
                " VALUES (:w, 'remediator test', 'acting', 'execution')"
            ),
            {"w": worker},
        )
        for _ in range(3):
            await session.execute(
                text(
                    "INSERT INTO core.autonomous_proposals"
                    " (proposal_id, goal, status, actions, scope, failure_reason,"
                    "  constitutional_constraints, execution_results)"
                    " VALUES (:p, 'a test', 'failed', '[]',"
                    "  cast(:scope as jsonb),"
                    "  'Actions failed: flow.build_test_for_symbol',"
                    "  cast(:symbol as jsonb), cast(:results as jsonb))"
                ),
                {
                    "p": str(uuid.uuid4()),
                    "scope": json.dumps({"files": [SOURCE]}),
                    "symbol": json.dumps({"symbol_name": "example"}),
                    "results": json.dumps(results),
                },
            )
        entry_id = str(uuid.uuid4())
        await session.execute(
            text(
                "INSERT INTO core.blackboard_entries"
                " (id, worker_uuid, entry_type, phase, status, subject, payload,"
                "  resolution_mechanism)"
                " VALUES (:i, :w, 'finding', 'audit', 'open', :s,"
                "  cast(:payload as jsonb), 'reaudit')"
            ),
            {
                "i": entry_id,
                "w": worker,
                "s": SUBJECT,
                "payload": json.dumps({"source_file": SOURCE, "file_path": SOURCE}),
            },
        )
        await session.commit()
    await BlackboardService().delegate_remediation_capped_findings(
        [entry_id],
        3,
        {
            "reason": "failure_cap_delegated",
            "capped_symbols": [{"symbol_name": "example", "attempt_count": 3}],
        },
    )
    return entry_id


async def _row(entry_id: str) -> tuple[str, str, dict[str, Any]]:
    async with get_session() as session:
        row = (
            await session.execute(
                text(
                    "SELECT status, resolution_mechanism, payload"
                    " FROM core.blackboard_entries WHERE id = :i"
                ),
                {"i": entry_id},
            )
        ).one()
    return row[0], row[1], row[2]


@pytest.mark.integration
async def test_it_returns_when_the_ai_was_never_asked() -> None:
    entry_id = await _delegated(NOT_ASKED)
    assert await _reopen_uncapped_findings(3) == 1
    status, closes, payload = await _row(entry_id)
    assert (status, closes) == ("open", "reaudit")
    assert payload == {"source_file": SOURCE, "file_path": SOURCE}


@pytest.mark.integration
async def test_it_stays_when_the_tries_are_used_up() -> None:
    entry_id = await _delegated(ASKED)
    assert await _reopen_uncapped_findings(3) == 0
    assert (await _row(entry_id))[:2] == ("indeterminate", "human")
