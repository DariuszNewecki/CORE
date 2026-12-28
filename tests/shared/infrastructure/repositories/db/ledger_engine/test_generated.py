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
