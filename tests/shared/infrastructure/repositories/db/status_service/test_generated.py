from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.infrastructure.repositories.db.status_service import status


@pytest.mark.asyncio
# ID: a984780c-f248-44e0-bdf1-e4a3fcd81779
async def test_status():
    session = MagicMock()
    execute_result = MagicMock()
    execute_result.scalar_one = MagicMock(return_value="PostgreSQL 16.0")
    session.execute = AsyncMock(return_value=execute_result)

    session_ctx = MagicMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=None)

    session_factory = MagicMock(return_value=session_ctx)

    assets = MagicMock()
    assets.origin = "package"
    manifest = MagicMock()

    inspection = MagicMock()
    inspection.applied = {"0001_init"}
    inspection.pending = ["0002_next"]
    inspection.ledger_present = True
    inspection.schema_present = True
    inspection.probe_failures = []
    inspection.baseline_suggestion = None

    with (
        patch(
            "shared.infrastructure.repositories.db.status_service.resolve_migration_assets",
            return_value=assets,
        ),
        patch(
            "shared.infrastructure.repositories.db.status_service.load_manifest",
            return_value=manifest,
        ),
        patch(
            "shared.infrastructure.repositories.db.status_service.inspect_ledger",
            new=AsyncMock(return_value=inspection),
        ),
    ):
        report = await status(session_factory=session_factory)

    assert report.is_connected is True
    assert report.db_version == "PostgreSQL 16.0"
    assert report.applied_migrations == {"0001_init"}
    assert report.pending_migrations == ["0002_next"]
    assert report.ledger_present is True
    assert report.schema_present is True
    assert report.assets_origin == "package"


from shared.infrastructure.repositories.db.status_service import StatusReport


# ID: 2573ec7a-e51a-4ccf-9736-8af4fa71a59a
def test_StatusReport_is_current() -> None:
    report = StatusReport(
        is_connected=True,
        db_version="1",
        applied_migrations=[],
        pending_migrations=[],
    )
    object.__setattr__(report, "ledger_present", True)
    object.__setattr__(report, "probe_failures", [])

    result = report.is_current

    assert isinstance(result, bool)
    assert result is True




# ID: 70ef422b-8582-4188-a334-a6695a50f6c0
def test_StatusReport():
    report = StatusReport(
        is_connected=True,
        db_version="15.3",
        applied_migrations={"0001", "0002"},
        pending_migrations=[],
    )
    assert report.is_current is True
    assert report.is_connected is True
    assert report.ledger_present is True
    assert report.schema_present is True
    assert report.probe_failures == []
    assert report.pending_migrations == []
