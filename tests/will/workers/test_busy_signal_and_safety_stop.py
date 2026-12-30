# tests/will/workers/test_busy_signal_and_safety_stop.py
"""When the busy signal and the safety stop may close (CORE-REQ-018)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from will.remediation import finding_state
from will.workers.repo_crawler import RepoCrawlerWorker
from will.workers.violation_executor import ViolationExecutorWorker


def _finding(n: int) -> dict:
    return {"id": f"f{n}", "payload": {"file_path": f"src/f{n}.py", "rule": "r"}}


async def _run_executor(claimed: list[dict], whole: bool, cap: int = 2):
    worker = object.__new__(ViolationExecutorWorker)
    worker._ctx = MagicMock()
    worker._files_per_cycle_max = cap
    worker._worker_uuid = uuid4()
    worker.post_heartbeat = AsyncMock()
    worker.post_report = AsyncMock()
    worker.post_finding = AsyncMock()
    worker._load_mapped_rule_ids = MagicMock(return_value=set())
    worker._process_file = AsyncMock(return_value=(False, []))
    close = AsyncMock()
    with (
        patch.object(
            finding_state,
            "claim_unmapped_findings",
            AsyncMock(return_value=(claimed, whole)),
        ),
        patch.object(
            finding_state, "query_file_attempt_count", AsyncMock(return_value=0)
        ),
        patch.object(finding_state, "release_findings", AsyncMock()),
        patch.object(finding_state, "close_busy_signal", close),
    ):
        await worker.run()
    return worker, close


@pytest.mark.parametrize("count", [0, 2], ids=["empty-queue", "fits"])
async def test_busy_signal_closes_when_the_whole_queue_fits(count: int) -> None:
    worker, close = await _run_executor([_finding(n) for n in range(count)], True)
    close.assert_awaited_once()
    assert close.await_args.kwargs == {"queued_files": count, "cap": 2}
    worker.post_finding.assert_not_awaited()


@pytest.mark.parametrize("count", [0, 2], ids=["failed-claim", "full-claim"])
async def test_busy_signal_stays_when_the_queue_was_not_seen(count: int) -> None:
    _, close = await _run_executor([_finding(n) for n in range(count)], False)
    close.assert_not_awaited()


async def test_busy_cycle_posts_with_self_resolve_and_does_not_close() -> None:
    worker, close = await _run_executor([_finding(n) for n in range(3)], True)
    close.assert_not_awaited()
    worker.post_finding.assert_awaited_once()
    kwargs = worker.post_finding.await_args.kwargs
    assert kwargs["subject"] == "coherence.violation_executor.blast_bound"
    assert kwargs["resolution_mechanism"] == "self_resolve"


@pytest.mark.parametrize(
    ("claimed", "remediable", "whole"),
    [(1, True, True), (2, True, False), (2, False, False)],
    ids=["below-limit", "full", "full-but-all-filtered-out"],
)
async def test_a_full_claim_is_not_the_whole_queue(
    claimed: int, remediable: bool, whole: bool
) -> None:
    svc = AsyncMock()
    svc.claim_unmapped_violation_findings.return_value = [
        _finding(n) for n in range(claimed)
    ]
    registry = MagicMock(get_blackboard_service=AsyncMock(return_value=svc))
    with (
        patch("body.services.service_registry.service_registry", registry),
        patch(
            "will.audit_violation.filter.is_autonomously_remediable_target",
            return_value=remediable,
        ),
    ):
        _, seen = await finding_state.claim_unmapped_findings(
            set(), claimed_by=uuid4(), limit=2
        )
    assert seen is whole


async def test_a_failed_claim_is_not_an_empty_queue() -> None:
    registry = MagicMock(get_blackboard_service=AsyncMock(side_effect=OSError("down")))
    with patch("body.services.service_registry.service_registry", registry):
        assert await finding_state.claim_unmapped_findings(
            set(), claimed_by=uuid4(), limit=2
        ) == ([], False)


async def _run_crawler(stats: dict) -> AsyncMock:
    worker = RepoCrawlerWorker()
    worker.post_heartbeat = AsyncMock()
    worker.post_report = AsyncMock()
    worker._blackboard._post_entry = AsyncMock()
    bb_svc = AsyncMock()
    bb_svc.resolve_open_findings_by_subject.return_value = 1
    crawl_svc = MagicMock(run_crawl=AsyncMock(return_value=stats))
    registry = MagicMock(
        get_crawl_service=AsyncMock(return_value=crawl_svc),
        get_blackboard_service=AsyncMock(return_value=bb_svc),
    )
    with patch("body.services.service_registry.service_registry", registry):
        await worker.run()
    return bb_svc.resolve_open_findings_by_subject


@pytest.mark.parametrize(
    "guard", [None, {"triggered": False, "proposed_reaps": 3}], ids=["none", "passed"]
)
async def test_safety_stop_closes_after_a_clean_crawl(guard: dict | None) -> None:
    stats = {"files_scanned": 40, "orphans_reaped": 0, "terminal_status": "completed"}
    if guard is not None:
        stats["coherence_guard"] = guard
    close = await _run_crawler(stats)
    close.assert_awaited_once()
    assert close.await_args.args == ("coherence.repo_artifacts.drift",)
    evidence = close.await_args.kwargs["evidence"]
    assert evidence["files_scanned"] == 40
    assert evidence["guard_triggered"] is False


@pytest.mark.parametrize(
    "stats",
    [
        {
            "files_scanned": 40,
            "terminal_status": "completed",
            "coherence_guard": {"triggered": True},
        },
        {"files_scanned": 40, "terminal_status": "partial"},
        {"files_scanned": 40, "terminal_status": "failed"},
        {"files_scanned": 0, "terminal_status": "completed"},
    ],
    ids=["guard-trips", "partial", "failed", "saw-nothing"],
)
async def test_safety_stop_stays_without_a_clean_crawl(stats: dict) -> None:
    (await _run_crawler(stats)).assert_not_awaited()
