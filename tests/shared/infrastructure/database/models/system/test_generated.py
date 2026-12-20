from __future__ import annotations

from shared.infrastructure.database.models.system import Migration


# ID: 4198e72b-8977-4314-9e9b-5397d9ba6450
def test_Migration():
    migration = Migration(id="migration_20240101_abc123")

    assert migration.id == "migration_20240101_abc123"
    assert Migration.__tablename__ == "_migrations"
    assert Migration.__table_args__ == ({"schema": "core"},)

    id_col = Migration.__table__.c.id
    assert id_col.primary_key is True

    reconciled_col = Migration.__table__.c.reconciled
    assert reconciled_col.nullable is False
