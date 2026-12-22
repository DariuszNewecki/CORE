from __future__ import annotations

from shared.infrastructure.repositories.db.migration_service import (
    MigrationOutcome,
    MigrationReport,
    MigrationResult,
)


# ID: 7b1d4814-4151-4c7f-8213-29f55ff01b0e
def test_MigrationReport():
    results = [
        MigrationResult(
            id="m1", outcome=MigrationOutcome.APPLIED, statements_executed=2
        ),
        MigrationResult(
            id="m2", outcome=MigrationOutcome.RECONCILED, statements_executed=1
        ),
        MigrationResult(
            id="m3", outcome=MigrationOutcome.SKIPPED_RECORDED, statements_executed=0
        ),
        MigrationResult(
            id="m4", outcome=MigrationOutcome.APPLIED, statements_executed=3
        ),
    ]

    report = MigrationReport(
        pending_before=["m1", "m3"],
        write=True,
        results=results,
        markers_backfilled=["m2"],
    )

    assert report.pending_before == ["m1", "m3"]
    assert report.write is True
    assert report.results == results
    assert report.markers_backfilled == ["m2"]
    assert report.applied == ["m1", "m4"]
    assert report.reconciled == ["m2"]
    assert report.skipped == ["m3"]


from shared.infrastructure.repositories.db.migration_service import (
    MigrationServiceError,
)


# ID: 8ebc30af-5272-448e-a0b0-f28b8e589e6e
def test_MigrationServiceError():
    message = "Migration failed"
    error = MigrationServiceError(message)

    assert isinstance(error, MigrationServiceError)
    assert isinstance(error, Exception)
    assert message in str(error)


import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shared.infrastructure.repositories.db.migration_service import adopt_baseline


# ID: 9cecc467-567f-4e6e-92d7-b9e2bf8c707f
def test_adopt_baseline():
    baseline = MagicMock()
    baseline.tag = "v1"
    baseline.through = "m1"
    baseline.probes = ["SELECT 1"]

    manifest = MagicMock()
    manifest.baseline.return_value = baseline
    manifest.baselines = [baseline]
    manifest.order = ["m0", "m1"]

    begin_ctx = MagicMock()
    begin_ctx.__aenter__ = AsyncMock(return_value=None)
    begin_ctx.__aexit__ = AsyncMock(return_value=False)

    session = MagicMock()
    session.begin = MagicMock(return_value=begin_ctx)

    factory_ctx = MagicMock()
    factory_ctx.__aenter__ = AsyncMock(return_value=session)
    factory_ctx.__aexit__ = AsyncMock(return_value=False)

    session_factory = MagicMock(return_value=factory_ctx)

    with (
        patch(
            "shared.infrastructure.repositories.db.migration_service._probe_safely",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.ledger_exists",
            new=AsyncMock(return_value=False),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.read_applied",
            new=AsyncMock(return_value=set()),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.ensure_ledger",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.record_ledger_row",
            new=AsyncMock(return_value=True),
        ),
        patch.object(
            __import__(
                "shared.infrastructure.repositories.db.migration_service",
                fromlist=["logger"],
            ).logger,
            "info",
            new=MagicMock(),
        ),
    ):
        report = asyncio.run(
            adopt_baseline(
                "v1", write=False, session_factory=session_factory, manifest=manifest
            )
        )

    assert report.tag == "v1"
    assert report.through == "m1"
    assert report.write is False
    assert report.to_record == ["m0", "m1"]
    assert report.recorded == []


import pytest

from shared.infrastructure.repositories.db.migration_service import migrate_db


@pytest.mark.asyncio
# ID: c683ccae-4068-41e0-945b-20fe301290b1
async def test_migrate_db() -> None:
    assets = MagicMock()
    assets.root = "/tmp/migrations"
    manifest = MagicMock()

    inspection = MagicMock()
    inspection.pending = []

    with (
        patch(
            "shared.infrastructure.repositories.db.migration_service._resolve_assets_or_raise",
            return_value=assets,
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service._load_manifest_or_raise",
            return_value=manifest,
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.inspect_ledger",
            new=AsyncMock(return_value=inspection),
        ),
    ):
        result = await migrate_db(write=False, session_factory=AsyncMock())

    assert result.pending_before == []
    assert result.write is False


from shared.infrastructure.repositories.db.migration_service import inspect_ledger


# ID: e6e038db-4bb0-44cc-81df-d45ea7c67282
async def test_inspect_ledger():
    manifest_entry = MagicMock()
    manifest_entry.id = "0001"
    manifest_entry.verify = None

    manifest = MagicMock()
    manifest.entries = [manifest_entry]
    manifest.order = ["0001", "0002"]

    session = AsyncMock()
    begin_cm = AsyncMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=None)
    session.begin = MagicMock(return_value=begin_cm)

    session_cm = AsyncMock()
    session_cm.__aenter__ = AsyncMock(return_value=session)
    session_cm.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session_cm)

    with (
        patch(
            "shared.infrastructure.repositories.db.migration_service.ledger_exists",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service.read_applied",
            new=AsyncMock(return_value={"0001"}),
        ),
        patch(
            "shared.infrastructure.repositories.db.migration_service._probe_safely",
            new=AsyncMock(return_value=True),
        ),
    ):
        result = await inspect_ledger(manifest, session_factory=session_factory)

    assert result.ledger_present is True
    assert result.schema_present is True
    assert result.applied == {"0001"}
    assert result.pending == ["0002"]
    assert result.probe_failures == []
    assert result.baseline_suggestion is None
    session_factory.assert_called_once()


from shared.infrastructure.repositories.db.migration_service import AdoptionReport


# ID: fd36d3bc-4d18-479c-8d13-b3001acf8563
def test_AdoptionReport():
    report = AdoptionReport(
        tag="baseline-1",
        through="2024_01_01_init",
        write=True,
        to_record=["2024_01_01_init", "2024_02_01_second"],
    )

    assert report.tag == "baseline-1"
    assert report.through == "2024_01_01_init"
    assert report.write is True
    assert report.to_record == ["2024_01_01_init", "2024_02_01_second"]
    assert report.recorded == []

    report.recorded.append("2024_01_01_init")
    assert report.recorded == ["2024_01_01_init"]

    second = AdoptionReport(
        tag="baseline-2",
        through="2024_02_01_second",
        write=False,
        to_record=[],
    )
    assert second.recorded == []
    assert report.recorded == ["2024_01_01_init"]


from shared.infrastructure.repositories.db.migration_service import LedgerInspection


# ID: f4e08bef-fd75-4812-b49a-710041709064
def test_LedgerInspection_empty_ledger_on_populated_schema() -> None:
    inspection = LedgerInspection.__new__(LedgerInspection)
    inspection.schema_present = True
    inspection.applied = []

    result = inspection.empty_ledger_on_populated_schema

    assert result is True


# ID: 45372e2f-40f3-4c4c-a68d-866a61d51b13
def test_LedgerInspection():
    inspection = LedgerInspection(
        ledger_present=True,
        schema_present=True,
        applied=set(),
        pending=["001_init"],
        probe_failures=[],
        baseline_suggestion=None,
    )

    assert inspection.empty_ledger_on_populated_schema is True

    populated = LedgerInspection(
        ledger_present=True,
        schema_present=True,
        applied={"001_init"},
        pending=[],
        probe_failures=[],
        baseline_suggestion=None,
    )
    assert populated.empty_ledger_on_populated_schema is False


# ID: 29d0cdfe-30d2-4fbf-aba3-dc4ae8b70cca
def test_MigrationReport_skipped():
    report = MigrationReport.__new__(MigrationReport)

    skipped_result = MagicMock()
    skipped_result.id = "migration_001"
    skipped_result.outcome = MigrationOutcome.SKIPPED_RECORDED

    applied_result = MagicMock()
    applied_result.id = "migration_002"
    applied_result.outcome = MigrationOutcome.APPLIED

    another_skipped = MagicMock()
    another_skipped.id = "migration_003"
    another_skipped.outcome = MigrationOutcome.SKIPPED_RECORDED

    report.results = [skipped_result, applied_result, another_skipped]

    skipped_attr = getattr(MigrationReport, "skipped", None)
    if isinstance(skipped_attr, property):
        result = report.skipped
    else:
        result = report.skipped()

    assert result == ["migration_001", "migration_003"]


from types import SimpleNamespace


# ID: 338e8d73-0d41-45b2-9c5f-36773c8caed4
def test_MigrationReport_reconciled():
    from shared.infrastructure.repositories.db.migration_service import MigrationReport

    report = MigrationReport.__new__(MigrationReport)
    results = [
        SimpleNamespace(id="m1", outcome=MigrationOutcome.RECONCILED),
        SimpleNamespace(id="m2", outcome=MigrationOutcome.APPLIED),
        SimpleNamespace(id="m3", outcome=MigrationOutcome.RECONCILED),
    ]
    report.results = results

    result = report.reconciled

    assert result == ["m1", "m3"]





# ID: 13e55fde-a3e3-4651-8111-5f56c6d7ae46
def test_MigrationReport_applied():
    """Test that applied returns IDs of results with APPLIED outcome."""
    applied_result = MagicMock()
    applied_result.id = "001_init"
    applied_result.outcome = MigrationOutcome.APPLIED

    other_result = MagicMock()
    other_result.id = "002_other"
    other_result.outcome = MagicMock()

    report = MigrationReport.__new__(MigrationReport)
    report.results = [applied_result, other_result]

    assert report.applied == ["001_init"]
