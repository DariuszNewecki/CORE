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
