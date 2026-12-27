from __future__ import annotations

from shared.infrastructure.repositories.db.migration_sql import MigrationSqlError


# ID: 54c25f47-41b1-4c61-b816-3a7c2c9634c1
def test_MigrationSqlError():
    exc = MigrationSqlError("migration file cannot be executed atomically")
    assert isinstance(exc, ValueError)
    assert "atomically" in str(exc)
