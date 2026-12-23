from __future__ import annotations

import uuid
from unittest.mock import MagicMock

from shared.infrastructure.database.models.governance import AuditRun


# ID: 35420438-6350-465a-8893-11e1a679cb6a
def test_AuditRun():
    run = AuditRun(source="manual", commit_sha="a" * 40, findings=[{"id": "f1"}])

    assert run.source == "manual"
    assert run.commit_sha == "a" * 40
    assert run.findings == [{"id": "f1"}]

    table = AuditRun.__table__
    assert AuditRun.__tablename__ == "audit_runs"
    assert AuditRun.__table_args__ == ({"schema": "core"},)

    assert "run_id" in table.columns
    assert table.columns["run_id"].primary_key is True
    assert table.columns["source"].nullable is False
    assert table.columns["commit_sha"].type.length == 40
    assert "findings" in table.columns

    # default callable produces a UUID
    default_fn = table.columns["run_id"].default
    assert default_fn is not None
    generated = default_fn.arg(MagicMock())
    assert isinstance(generated, uuid.UUID)
