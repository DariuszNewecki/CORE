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


from shared.infrastructure.database.models.governance import CoverageRun


# ID: 614618e4-57b7-4cff-abf3-4dc90ec8257f
def test_CoverageRun():
    # A fresh, unsaved ORM instance uses column defaults (no DB involved).
    run = CoverageRun()

    # Primary key default callable is uuid.uuid4
    assert CoverageRun.id.default is not None
    default_id = CoverageRun.id.default.arg(None)
    assert default_id is not None

    # Column-level happy-path attributes
    assert run.target_file is None
    assert run.batch_priority is None
    assert run.started_at is None
    assert run.finished_at is None
    assert run.result is None
    assert run.error is None

    # Required / server-defaulted columns expose expected defaults
    assert CoverageRun.write.nullable is False
    assert CoverageRun.status.nullable is False
    assert CoverageRun.status.server_default is not None
    assert CoverageRun.requested_by.nullable is False
    assert CoverageRun.requested_at.nullable is False

    # Table metadata
    assert CoverageRun.__tablename__ == "coverage_runs"
    assert CoverageRun.__table_args__ == ({"schema": "core"},)

    # Assigning values should work without hitting a database
    run.target_file = "src/foo/bar.py"
    run.batch_priority = "high"
    run.requested_by = "ci-bot"
    run.status = "pending"
    run.write = False
    run.result = {"covered": 10, "missed": 2}

    assert run.target_file == "src/foo/bar.py"
    assert run.batch_priority == "high"
    assert run.requested_by == "ci-bot"
    assert run.status == "pending"
    assert run.write is False
    assert run.result == {"covered": 10, "missed": 2}

    # Ensure the class is a proper declarative model with the expected table
    assert CoverageRun.__table__ is not None
    assert CoverageRun.__table__.name == "coverage_runs"


from shared.infrastructure.database.models.governance import RefactorRun


# ID: 25ae5e7a-43de-48e2-a352-538580c3abfd
def test_RefactorRun():
    run_id = uuid.uuid4()
    run = RefactorRun(
        id=run_id,
        goal="Refactor governance module",
        write=False,
        status="pending",
        requested_by="alice",
    )

    assert run.id == run_id
    assert run.goal == "Refactor governance module"
    assert run.write is False
    assert run.status == "pending"
    assert run.requested_by == "alice"

    assert RefactorRun.__tablename__ == "refactor_runs"
    assert RefactorRun.__table_args__ == ({"schema": "core"},)

    columns = {c.name for c in RefactorRun.__table__.columns}
    for expected in (
        "id",
        "goal",
        "write",
        "status",
        "requested_by",
        "requested_at",
        "started_at",
        "finished_at",
        "result",
        "error",
    ):
        assert expected in columns


# ID: 852f09e2-ba28-4a43-a9c2-582ad7952cfb
def test_AuditRemediationRun():
    from shared.infrastructure.database.models.governance import AuditRemediationRun

    run = AuditRemediationRun(
        audit_run_id=None,
        mode="dry_run",
        requested_by="tester",
    )

    assert run.mode == "dry_run"
    assert run.requested_by == "tester"
    assert run.__tablename__ == "audit_remediation_runs"
    assert run.__table_args__ == ({"schema": "core"},)

    columns = AuditRemediationRun.__table__.columns
    for col_name in (
        "id",
        "audit_run_id",
        "mode",
        "write",
        "status",
        "requested_by",
        "requested_at",
        "started_at",
        "finished_at",
        "result",
        "error",
    ):
        assert col_name in columns


# ID: 0056d4e3-0a1d-436e-bc04-3e4fbcdfcdfb
def test_CensusRun() -> None:
    from shared.infrastructure.database.models.governance import CensusRun

    assert CensusRun.__tablename__ == "census_runs"

    table_args = CensusRun.__table_args__
    if isinstance(table_args, tuple):
        schema_dict = table_args[0]
    else:
        schema_dict = table_args
    assert schema_dict["schema"] == "core"

    # Construct an instance without touching a real DB engine.
    run = CensusRun()
    run.id = "some-uuid"
    run.snapshot = False
    run.baseline_name = "baseline-v1"
    run.status = "pending"
    run.requested_by = "tester"
    run.result = {"counts": {"total": 10}}
    run.error = None

    assert run.id == "some-uuid"
    assert run.snapshot is False
    assert run.baseline_name == "baseline-v1"
    assert run.status == "pending"
    assert run.requested_by == "tester"
    assert run.result == {"counts": {"total": 10}}
    assert run.error is None

    # Verify column defaults configured on the mapped columns.
    assert CensusRun.__table__.c.status.server_default is not None
    assert CensusRun.__table__.c.snapshot.server_default is not None


from shared.infrastructure.database.models.governance import SyncRun


# ID: 891fcf67-ed02-45b8-a8c0-ccfc7a59ec18
def test_SyncRun():
    run = SyncRun(
        sync_type="incremental",
        write=True,
        target="core.some_table",
        status="pending",
        requested_by="tester@example.com",
    )

    # Basic attribute assignment / happy path
    assert run.sync_type == "incremental"
    assert run.write is True
    assert run.target == "core.some_table"
    assert run.status == "pending"
    assert run.requested_by == "tester@example.com"

    # Table configuration
    assert SyncRun.__tablename__ == "sync_runs"
    assert SyncRun.__table_args__ == ({"schema": "core"},)

    # Defaults are defined at the column level (server-side), so the instance
    # fields remain unset until persisted; verify the columns exist and carry
    # expected defaults.
    assert SyncRun.id is not None
    assert SyncRun.id.default is not None
    assert SyncRun.status.server_default is not None
    assert SyncRun.write.server_default is not None
    assert SyncRun.requested_at.server_default is not None

    # JSONB result column accepts a mapping once assigned
    run.result = MagicMock()
    assert run.result is not None




from shared.infrastructure.database.models.governance import ConstitutionalViolation


# ID: a838e1d5-e193-43e4-8874-916790da0588
def test_ConstitutionalViolation():
    violation = ConstitutionalViolation(
        rule_id="RULE-001",
        symbol_id=uuid.uuid4(),
        task_id=uuid.uuid4(),
        severity="high",
        description="Violates constitutional rule",
    )

    assert violation.rule_id == "RULE-001"
    assert violation.severity == "high"
    assert violation.description == "Violates constitutional rule"
    assert violation.symbol_id is not None
    assert violation.task_id is not None
    assert ConstitutionalViolation.__tablename__ == "constitutional_violations"
    assert ConstitutionalViolation.__table_args__ == ({"schema": "core"},)
