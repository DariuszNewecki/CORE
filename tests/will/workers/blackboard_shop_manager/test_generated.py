"""Tests for BlackboardShopManager.

2026-06-07 (#572 Cat B batch 19): converted from unittest.TestCase
``setUp`` to a pytest fixture. The autogen vintage relied on the
unittest setUp lifecycle, which our direct-invocation probe runner
doesn't honour (pytest itself would, but the test was clearly a
single-instance shape better expressed as a fixture). One smoke test
preserved.
"""

from __future__ import annotations

import pytest

from will.workers.blackboard_shop_manager import BlackboardShopManager


@pytest.fixture
# ID: 6729effb-49c2-4179-b445-a942536a270d
def shop_manager() -> BlackboardShopManager:
    return BlackboardShopManager()


# ID: 1edda2ff-ad6c-46b5-aa0a-22dcd5cb51cd
def test_initialization(shop_manager: BlackboardShopManager) -> None:
    """BlackboardShopManager instantiates with no args and is an instance
    of its own class — the basic import + construction smoke check."""
    assert isinstance(shop_manager, BlackboardShopManager)


from unittest.mock import AsyncMock, MagicMock, patch


# ID: f541bc32-0a01-441d-8a07-fd4c0b7223fb
def test_BlackboardShopManager_run() -> None:
    worker = BlackboardShopManager()

    worker.post_heartbeat = AsyncMock()
    worker.post_finding = AsyncMock()
    worker.post_report = AsyncMock()
    worker.post_observation = AsyncMock()

    worker._sweep_resolved_stale_alerts = AsyncMock(return_value=0)
    worker._sweep_telemetry_keep_last_n = AsyncMock(return_value=0)
    worker._sweep_terminal_history = AsyncMock(return_value=0)
    worker._sweep_delegate_findings_ttl = AsyncMock(return_value=0)
    worker._sweep_orphaned_claims = AsyncMock(
        return_value={"released": [], "abandoned": [], "skipped": False}
    )
    worker._sweep_retired_rule_findings = AsyncMock(
        return_value={"resolved": 0, "retired_rules": [], "skipped": False}
    )
    worker._fetch_stale_entries = AsyncMock(
        return_value=[
            {
                "id": 1,
                "entry_type": "claim",
                "subject": "some.subject",
                "worker_uuid": "uuid-1",
                "status": "open",
                "age_seconds": 120,
                "sla_seconds": 60,
            }
        ]
    )
    worker._fetch_existing_findings = AsyncMock(return_value=set())
    worker._count_active_entries = AsyncMock(return_value=1)

    with patch(
        "will.workers.blackboard_shop_manager._CFG",
        MagicMock(reclaim_cap_n=3),
    ):
        import asyncio

        asyncio.run(worker.run())

    worker.post_heartbeat.assert_awaited_once()
    worker.post_finding.assert_awaited_once()
    worker.post_report.assert_awaited_once()
    worker.post_observation.assert_not_awaited()

    finding_kwargs = worker.post_finding.await_args.kwargs
    assert finding_kwargs["subject"] == "blackboard.entry_stale::1"
    assert finding_kwargs["resolution_mechanism"] == "self_resolve"

    report_kwargs = worker.post_report.await_args.kwargs
    assert report_kwargs["subject"] == "blackboard_shop_manager.run.complete"
    assert report_kwargs["payload"]["flagged"] == 1
    assert report_kwargs["payload"]["entries_checked"] == 1


import pytest


@pytest.mark.asyncio
# ID: 03313adc-30d1-4971-bdaf-f92ff00c444c
async def test_BlackboardShopManager() -> None:
    worker = BlackboardShopManager()

    # Mock worker async posting methods (instance attributes)
    worker.post_heartbeat = AsyncMock()
    worker.post_finding = AsyncMock()
    worker.post_report = AsyncMock()
    worker.post_observation = AsyncMock()

    # Mock internal sweep/fetch helpers on the instance to isolate run()
    worker._sweep_resolved_stale_alerts = AsyncMock(return_value=0)
    worker._sweep_telemetry_keep_last_n = AsyncMock(return_value=0)
    worker._sweep_terminal_history = AsyncMock(return_value=0)
    worker._sweep_delegate_findings_ttl = AsyncMock(return_value=0)
    worker._sweep_orphaned_claims = AsyncMock(
        return_value={"skipped": False, "released": [], "abandoned": []}
    )
    worker._sweep_retired_rule_findings = AsyncMock(
        return_value={"resolved": 0, "retired_rules": [], "skipped": False}
    )
    worker._count_active_entries = AsyncMock(return_value=3)

    stale_entry = {
        "id": "11111111-1111-1111-1111-111111111111",
        "entry_type": "finding",
        "subject": "some.subject",
        "worker_uuid": "22222222-2222-2222-2222-222222222222",
        "status": "open",
        "age_seconds": 9999,
        "sla_seconds": 3600,
    }
    worker._fetch_stale_entries = AsyncMock(return_value=[stale_entry])
    worker._fetch_existing_findings = AsyncMock(return_value=set())

    await worker.run()

    worker.post_heartbeat.assert_awaited_once()
    worker._fetch_stale_entries.assert_awaited_once()
    worker._fetch_existing_findings.assert_awaited_once()
    worker.post_finding.assert_awaited_once()
    worker.post_report.assert_awaited_once()
    report_kwargs = worker.post_report.await_args.kwargs
    assert report_kwargs["payload"]["flagged"] == 1
    assert report_kwargs["payload"]["entries_checked"] == 3



import pytest


@pytest.mark.asyncio
# ID: f8d9f694-5fc0-46dc-afe4-2929cf16e419
async def test_blackboard_shop_manager_run():
    worker = BlackboardShopManager.__new__(BlackboardShopManager)

    worker.post_heartbeat = AsyncMock()
    worker.post_finding = AsyncMock()
    worker.post_report = AsyncMock()
    worker.post_observation = AsyncMock()

    worker._sweep_resolved_stale_alerts = AsyncMock(return_value=0)
    worker._sweep_telemetry_keep_last_n = AsyncMock(return_value=0)
    worker._sweep_terminal_history = AsyncMock(return_value=0)
    worker._sweep_delegate_findings_ttl = AsyncMock(return_value=0)
    worker._sweep_orphaned_claims = AsyncMock(
        return_value={"skipped": False, "released": [], "abandoned": []}
    )
    worker._sweep_retired_rule_findings = AsyncMock(
        return_value={"resolved": 0, "retired_rules": [], "skipped": False}
    )
    worker._fetch_stale_entries = AsyncMock(
        return_value=[
            {
                "id": 42,
                "entry_type": "type_a",
                "subject": "some.subject",
                "worker_uuid": "uuid-123",
                "status": "open",
                "age_seconds": 600,
                "sla_seconds": 300,
            }
        ]
    )
    worker._fetch_existing_findings = AsyncMock(return_value=set())
    worker._count_active_entries = AsyncMock(return_value=7)

    await worker.run()

    worker.post_heartbeat.assert_awaited_once()
    worker._sweep_resolved_stale_alerts.assert_awaited_once()
    worker._sweep_telemetry_keep_last_n.assert_awaited_once()
    worker._sweep_delegate_findings_ttl.assert_awaited_once()
    worker._sweep_orphaned_claims.assert_awaited_once()
    worker._sweep_retired_rule_findings.assert_awaited_once()
    worker._fetch_stale_entries.assert_awaited_once()
    worker._fetch_existing_findings.assert_awaited_once()

    worker.post_finding.assert_awaited_once()
    call_kwargs = worker.post_finding.await_args.kwargs
    assert call_kwargs["subject"] == "blackboard.entry_stale::42"
    assert call_kwargs["resolution_mechanism"] == "self_resolve"
    assert call_kwargs["payload"]["entry_id"] == "42"

    worker.post_observation.assert_not_awaited()

    worker.post_report.assert_awaited_once()
    report_kwargs = worker.post_report.await_args.kwargs
    assert report_kwargs["subject"] == "blackboard_shop_manager.run.complete"
    assert report_kwargs["payload"]["flagged"] == 1
    assert report_kwargs["payload"]["entries_checked"] == 7
