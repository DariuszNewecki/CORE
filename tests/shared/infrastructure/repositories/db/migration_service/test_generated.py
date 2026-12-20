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
