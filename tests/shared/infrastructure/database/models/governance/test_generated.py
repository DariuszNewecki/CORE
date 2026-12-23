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




# ID: d761b48d-d12d-46f4-ba43-caf006b85179
def test_FixRun():
    from shared.infrastructure.database.models.governance import FixRun

    run = FixRun(
        kind="apply_patch",
        fix_id="fix-123",
        target_files=["src/app.py"],
        write=True,
        status="pending",
        requested_by="user-42",
    )

    assert run.kind == "apply_patch"
    assert run.fix_id == "fix-123"
    assert run.target_files == ["src/app.py"]
    assert run.write is True
    assert run.status == "pending"
    assert run.requested_by == "user-42"
    assert FixRun.__tablename__ == "fix_runs"
    assert run.id is None  # default applied on insert

    # Mocked persistence hook (no real DB I/O)
    session = MagicMock()
    session.add(run)
    session.flush()
    session.add.assert_called_once_with(run)
    session.flush.assert_called_once()
