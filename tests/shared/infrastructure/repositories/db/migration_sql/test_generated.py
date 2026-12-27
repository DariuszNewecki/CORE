from __future__ import annotations

from shared.infrastructure.repositories.db.migration_sql import MigrationSqlError


# ID: 54c25f47-41b1-4c61-b816-3a7c2c9634c1
def test_MigrationSqlError():
    exc = MigrationSqlError("migration file cannot be executed atomically")
    assert isinstance(exc, ValueError)
    assert "atomically" in str(exc)


from shared.infrastructure.repositories.db.migration_sql import TransactionControlError


# ID: b1a02610-cd4c-4936-8f1b-0254470f2e35
def test_TransactionControlError():
    err = TransactionControlError("mid-transaction control statements are not allowed")
    assert isinstance(err, TransactionControlError)
    assert str(err) == "mid-transaction control statements are not allowed"


from shared.infrastructure.repositories.db.migration_sql import (
    NonTransactionalStatementError,
)


# ID: ac39fbca-71e6-4f8c-b768-d67396fbb5b4
def test_NonTransactionalStatementError():
    exc = NonTransactionalStatementError(
        "CREATE INDEX CONCURRENTLY cannot run inside a transaction"
    )
    assert isinstance(exc, NonTransactionalStatementError)
    assert isinstance(exc, Exception)
    assert "CONCURRENTLY" in str(exc)
