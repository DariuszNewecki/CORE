# tests/body/services/blackboard_service/test_nothing_closes_by_time.py
"""Open findings close on evidence, never on age (CORE-REQ-018).

Integration tests: the real database constraint and the real upsert decide.
"""

from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text

from body.services.service_registry import service_registry
from shared.infrastructure.database.session_manager import get_session
from will.remediation import finding_state
from will.workers.blackboard_shop_manager import BlackboardShopManager
from will.workers.repo_crawler import RepoCrawlerWorker
from will.workers.violation_executor import ViolationExecutorWorker


pytestmark = pytest.mark.integration

BUSY = "coherence.violation_executor.blast_bound"
STOP = "coherence.repo_artifacts.drift"


@pytest.fixture(autouse=True)
def _prime_service_registry() -> None:
    service_registry.prime(get_session)


async def _rows(subject: str) -> list:
    async with get_session() as session:
        result = await session.execute(
            text(
                "SELECT status, occurrence_count, payload "
                "FROM core.blackboard_entries WHERE subject = :s ORDER BY created_at"
            ),
            {"s": subject},
        )
        return list(result.fetchall())


async def _executor_cycle(files: int, whole: bool) -> None:
    worker = ViolationExecutorWorker(core_context=MagicMock())
    await worker._register()
    worker._files_per_cycle_max = 1
    worker._load_mapped_rule_ids = MagicMock(return_value=set())
    worker._process_file = AsyncMock(return_value=(False, []))
    findings = [
        {"id": str(uuid.uuid4()), "payload": {"file_path": f"src/f{n}.py"}}
        for n in range(files)
    ]
    with patch.object(
        finding_state,
        "claim_unmapped_findings",
        AsyncMock(return_value=(findings, whole)),
    ):
        await worker.run()


async def test_busy_signal_is_stored_once_and_closes_when_the_queue_fits() -> None:
    await _executor_cycle(files=3, whole=True)
    await _executor_cycle(files=3, whole=True)
    rows = await _rows(BUSY)
    assert [(r.status, r.occurrence_count) for r in rows] == [("open", 2)]

    await _executor_cycle(files=1, whole=False)
    assert [r.status for r in await _rows(BUSY)] == ["open"]

    await _executor_cycle(files=1, whole=True)
    (row,) = await _rows(BUSY)
    assert row.status == "resolved"
    assert row.payload["resolution"]["evidence"] == {"queued_files": 1, "cap": 1}


async def _crawl(guard: dict | None) -> None:
    worker = RepoCrawlerWorker()
    await worker._register()
    stats = {
        "files_scanned": 40,
        "orphans_reaped": 0,
        "terminal_status": "completed",
        "coherence_guard": guard,
    }
    crawl_svc = MagicMock(run_crawl=AsyncMock(return_value=stats))
    with patch.object(
        service_registry, "get_crawl_service", AsyncMock(return_value=crawl_svc)
    ):
        await worker.run()


async def test_safety_stop_stays_while_the_guard_trips_then_closes() -> None:
    tripped = {"triggered": True, "trigger": "reap_too_large", "proposed_reaps": 900}
    await _crawl(tripped)
    await _crawl(tripped)
    assert [r.status for r in await _rows(STOP)] == ["open"]

    await _crawl(None)
    (row,) = await _rows(STOP)
    assert row.status == "resolved"
    resolution = row.payload["resolution"]
    assert resolution["resolved_by"] == "repo_crawler"
    assert resolution["resolution_authority"] == "system.audit"
    assert resolution["evidence"]["files_scanned"] == 40


async def test_an_old_open_finding_survives_a_shop_manager_cycle() -> None:
    worker = BlackboardShopManager()
    await worker._register()
    async with get_session() as session:
        for subject, mechanism in ((BUSY, "self_resolve"), (STOP, "human")):
            await session.execute(
                text(
                    """
                    INSERT INTO core.blackboard_entries
                        (id, worker_uuid, entry_type, phase, status, subject, payload,
                         resolution_mechanism, created_at, updated_at, last_seen_at)
                    VALUES
                        (:id, :w, 'finding', 'audit', 'open', :s, cast(:p as jsonb), :m,
                         now() - interval '30 days', now() - interval '30 days',
                         now() - interval '30 days')
                    """
                ),
                {
                    "id": uuid.uuid4(),
                    "w": worker._worker_uuid,
                    "s": subject,
                    "p": json.dumps({"rule_id": subject}),
                    "m": mechanism,
                },
            )
        await session.commit()

    await worker.run()

    assert [r.status for r in await _rows(BUSY)] == ["open"]
    assert [r.status for r in await _rows(STOP)] == ["open"]
