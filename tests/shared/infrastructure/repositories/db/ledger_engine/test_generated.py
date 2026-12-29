from __future__ import annotations

import pytest

from shared.infrastructure.repositories.db.ledger_engine import LedgerEngineError


# ID: 0fe24e63-1957-4963-baeb-e76ec4c85d74
def test_LedgerEngineError():
    error = LedgerEngineError("migration refused")
    assert isinstance(error, RuntimeError)
    assert str(error) == "migration refused"
    with pytest.raises(LedgerEngineError):
        raise LedgerEngineError("migration failed")


from shared.infrastructure.repositories.db.ledger_engine import MigrationOutcome


# ID: c9e7d2b5-ec6e-414e-9985-d8191920330a
def test_MigrationOutcome():
    assert MigrationOutcome.APPLIED.value == "applied"
    assert MigrationOutcome.RECONCILED.value == "reconciled"
    assert MigrationOutcome.SKIPPED_RECORDED.value == "skipped_recorded"

    assert MigrationOutcome("applied") is MigrationOutcome.APPLIED
    assert isinstance(MigrationOutcome.APPLIED, str)
    assert MigrationOutcome.APPLIED == "applied"
    assert {m.name for m in MigrationOutcome} == {
        "APPLIED",
        "RECONCILED",
        "SKIPPED_RECORDED",
    }


from shared.infrastructure.repositories.db.ledger_engine import MigrationResult


# ID: 07bde655-a6c5-4476-8fab-cde7087d205d
def test_MigrationResult():
    outcome = object()
    result = MigrationResult(
        id="mig_001",
        outcome=outcome,
        statements_executed=3,
    )

    assert result.id == "mig_001"
    assert result.outcome is outcome
    assert result.statements_executed == 3
    assert result.marker_recorded is True


from unittest.mock import AsyncMock, MagicMock

from shared.infrastructure.repositories.db.ledger_engine import ledger_exists


@pytest.mark.asyncio
# ID: 32f0c6e1-f486-4e2f-984c-7a7e6b02a256
async def test_ledger_exists():
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = "core._migrations"

    mock_session = MagicMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    result = await ledger_exists(mock_session)

    assert result is True
    mock_session.execute.assert_awaited_once()


import pytest

from shared.infrastructure.repositories.db.ledger_engine import (
    ledger_has_reconciled_column,
)


@pytest.mark.asyncio
# ID: 4ea1c9b9-aa03-4134-8855-52c7cac44ce8
async def test_ledger_has_reconciled_column():
    result = MagicMock()
    result.scalar_one.return_value = True

    session = AsyncMock()
    session.execute = AsyncMock(return_value=result)

    assert await ledger_has_reconciled_column(session) is True

    session.execute.assert_awaited_once()
    args, _ = session.execute.call_args
    assert "reconciled" in str(args[0])
    assert "information_schema.columns" in str(args[0])


from unittest.mock import patch

import pytest

from shared.infrastructure.repositories.db.ledger_engine import read_applied


@pytest.mark.asyncio
# ID: 5652a75f-9da1-43f1-9896-e5531749ff65
async def test_read_applied():
    session = MagicMock()
    result = MagicMock()
    result.__iter__ = MagicMock(return_value=iter([("001_init",), ("002_users",)]))
    session.execute = AsyncMock(return_value=result)

    with patch(
        "shared.infrastructure.repositories.db.ledger_engine.ledger_exists",
        new=AsyncMock(return_value=True),
    ):
        applied = await read_applied(session)

    assert applied == {"001_init", "002_users"}
    session.execute.assert_awaited_once()


from shared.infrastructure.repositories.db.ledger_engine import get_applied


# ID: 64f38c54-2dc0-44e1-95c7-b95c755b77d8
async def test_get_applied():
    session = MagicMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)

    session_factory = MagicMock(return_value=session)
    expected = {"0001_init"}

    with patch(
        "shared.infrastructure.repositories.db.ledger_engine.read_applied",
        new=AsyncMock(return_value=expected),
    ) as mock_read_applied:
        result = await get_applied(session_factory=session_factory)

    assert result == expected
    session_factory.assert_called_once_with()
    mock_read_applied.assert_awaited_once_with(session)


import pytest

from shared.infrastructure.repositories.db.ledger_engine import run_probe


@pytest.mark.asyncio
# ID: 626978ae-b210-46f7-b681-98ccbaec0bf2
async def test_run_probe():
    session = MagicMock()
    result = MagicMock()
    result.scalar_one.return_value = True
    session.execute = AsyncMock(return_value=result)

    assert await run_probe(session, "SELECT TRUE") is True

    session.execute.assert_awaited_once()
    result.scalar_one.assert_called_once_with()


from contextlib import asynccontextmanager

from shared.infrastructure.repositories.db.ledger_engine import ensure_ledger


# ID: 20344f8a-04b7-4757-8fcd-34e0563162cc
async def test_ensure_ledger():
    session = AsyncMock()

    @asynccontextmanager
    async def _begin_cm():
        yield None

    session.begin = MagicMock(side_effect=lambda: _begin_cm())

    @asynccontextmanager
    async def _session_cm():
        yield session

    session_factory = MagicMock(return_value=_session_cm())

    with patch(
        "shared.infrastructure.repositories.db.ledger_engine.text",
        side_effect=lambda sql: sql,
    ):
        await ensure_ledger(session_factory)

    session_factory.assert_called_once()
    session.begin.assert_called_once()
    session.execute.assert_awaited()
    assert session.execute.await_count == 2
    executed_sql = [call.args[0] for call in session.execute.await_args_list]
    assert executed_sql[0] == "create schema if not exists core"
    assert "create table if not exists core._migrations" in executed_sql[1]


import pytest

from shared.infrastructure.repositories.db.ledger_engine import (
    backfill_reconciled_markers,
)


@pytest.mark.asyncio
# ID: 24c824ef-347d-4554-a6f6-0781d9ba5255
async def test_backfill_reconciled_markers():
    """Happy path: rows are updated and returned when the column exists."""
    mig_ids = ["mig-1", "mig-2"]

    # Mock session whose execute() returns results for the update query.
    execute_result = MagicMock()
    execute_result.__iter__ = MagicMock(return_value=iter([("mig-1",), ("mig-2",)]))

    session = AsyncMock()
    session.execute = AsyncMock(return_value=execute_result)

    # session.begin() must be an async context manager.
    begin_cm = AsyncMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=None)
    session.begin = MagicMock(return_value=begin_cm)

    @asynccontextmanager
    # ID: 026e67c3-ebc1-4df1-9232-f8ded777bbb2
    async def fake_session_factory():
        yield session

    with patch(
        "shared.infrastructure.repositories.db.ledger_engine.ledger_has_reconciled_column",
        new=AsyncMock(return_value=True),
    ):
        updated = await backfill_reconciled_markers(
            mig_ids, session_factory=fake_session_factory
        )

    assert updated == ["mig-1", "mig-2"]
    # advisory lock execute + update execute
    assert session.execute.await_count == 2


import pytest

from shared.infrastructure.repositories.db.ledger_engine import record_ledger_row


@pytest.mark.asyncio
# ID: da90c6a0-47df-4ac2-9ef9-94bbb5997339
async def test_record_ledger_row():
    session = MagicMock()
    session.execute = AsyncMock()
    session.begin = MagicMock()
    session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    session.begin.return_value.__aexit__ = AsyncMock(return_value=None)

    @asynccontextmanager
    # ID: 6316cd3d-a7f4-4e11-ba11-0c94d9435b81
    async def session_factory():
        yield session

    with (
        patch(
            "shared.infrastructure.repositories.db.ledger_engine.read_applied",
            new=AsyncMock(return_value=set()),
        ) as mock_read_applied,
        patch(
            "shared.infrastructure.repositories.db.ledger_engine._record",
            new=AsyncMock(return_value=None),
        ) as mock_record,
    ):
        result = await record_ledger_row(
            "mig-001", reconciled=True, session_factory=session_factory
        )

    assert result is True
    mock_read_applied.assert_awaited_once_with(session)
    mock_record.assert_awaited_once_with(session, "mig-001", reconciled=True)
    session.execute.assert_awaited_once()


from pathlib import Path

import pytest

from shared.infrastructure.repositories.db.ledger_engine import (
    MigrationEntry,
    apply_migration,
)


@pytest.mark.asyncio
# ID: 7e709560-18fe-4dd2-97d8-06ded049e80e
async def test_apply_migration(tmp_path: Path):
    sql_path = tmp_path / "001.sql"
    sql_path.write_text(
        "-- name: create-table\nCREATE TABLE foo (id INT);\n", encoding="utf-8"
    )

    entry = MigrationEntry(
        id="001_create_table",
        transactional=True,
        reconcilable=False,
        verify=None,
    )

    session = AsyncMock()
    session.begin = MagicMock()
    session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    session.begin.return_value.__aexit__ = AsyncMock(return_value=False)
    session.execute = AsyncMock()
    session_factory = MagicMock()
    session_factory.return_value.__aenter__ = AsyncMock(return_value=session)
    session_factory.return_value.__aexit__ = AsyncMock(return_value=False)

    prepared = MagicMock()
    prepared.statements = ["CREATE TABLE foo (id INT)"]

    with (
        patch(
            "shared.infrastructure.repositories.db.ledger_engine.prepare_migration_sql",
            return_value=prepared,
        ),
        patch(
            "shared.infrastructure.repositories.db.ledger_engine.read_applied",
            new=AsyncMock(return_value=set()),
        ),
        patch(
            "shared.infrastructure.repositories.db.ledger_engine._record",
            new=AsyncMock(return_value=False),
        ),
    ):
        result = await apply_migration(entry, sql_path, session_factory=session_factory)

    assert result == MigrationResult(
        entry.id, MigrationOutcome.APPLIED, len(prepared.statements)
    )
    assert session.execute.await_count == 2  # lock + statement


from shared.infrastructure.repositories.db.ledger_engine import describe


# ID: 050b0bab-defc-46f9-bc13-c8b5f2d6f18c
def test_describe():
    result = MagicMock()
    result.id = "migration-001"
    result.outcome = MagicMock()
    result.outcome.value = "applied"
    result.statements_executed = 3

    described = describe(result)

    assert described == {
        "id": "migration-001",
        "outcome": "applied",
        "statements_executed": 3,
    }
