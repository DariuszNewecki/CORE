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


from shared.infrastructure.repositories.db.migration_sql import PreparedMigration


# ID: 6cf21823-b45d-4992-a957-891288370bbb
def test_PreparedMigration():
    migration = PreparedMigration(
        statements=("CREATE TABLE foo (id INT)", "INSERT INTO foo VALUES (1)"),
        stripped_leading_begin=True,
        stripped_trailing_commit=True,
    )

    assert migration.statements == (
        "CREATE TABLE foo (id INT)",
        "INSERT INTO foo VALUES (1)",
    )
    assert isinstance(migration.statements, tuple)
    assert migration.stripped_leading_begin is True
    assert migration.stripped_trailing_commit is True


from shared.infrastructure.repositories.db.migration_sql import prepare_migration_sql


# ID: b77972ee-d669-44b6-bc45-efa7bab79309
def test_prepare_migration_sql():
    sql = "BEGIN;\nCREATE TABLE foo (id INT);\nCOMMIT;\n"
    result = prepare_migration_sql(sql, source="test.sql")

    assert len(result.statements) == 1
    assert "CREATE TABLE foo" in result.statements[0]
    assert result.stripped_leading_begin is True
    assert result.stripped_trailing_commit is True


from unittest.mock import MagicMock, patch

from shared.infrastructure.repositories.db.migration_sql import lint_migration_file


# ID: 75def8ba-7227-47bf-8446-4604e3558a5f
def test_lint_migration_file(tmp_path):
    migration_file = tmp_path / "0001_create_users.sql"
    migration_file.write_text("CREATE TABLE users (id INT);", encoding="utf-8")

    expected = MagicMock()
    with patch(
        "shared.infrastructure.repositories.db.migration_sql.prepare_migration_sql",
        return_value=expected,
    ) as mock_prepare:
        result = lint_migration_file(migration_file)

    assert result is expected
    mock_prepare.assert_called_once_with(
        "CREATE TABLE users (id INT);", source="0001_create_users.sql"
    )
