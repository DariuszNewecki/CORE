from __future__ import annotations

import uuid

from shared.infrastructure.database.models.workers import WorkerRegistry


# ID: e56d444e-7d09-4a7d-85f2-8b77e0bc88dc
def test_WorkerRegistry():
    worker_uuid = uuid.uuid4()
    registry = WorkerRegistry(
        worker_uuid=worker_uuid,
        worker_name="sensing-worker-1",
        worker_class="sensing",
        phase="runtime",
    )

    assert registry.worker_uuid == worker_uuid
    assert registry.worker_name == "sensing-worker-1"
    assert registry.worker_class == "sensing"
    assert registry.phase == "runtime"
    assert WorkerRegistry.__tablename__ == "worker_registry"
    assert WorkerRegistry.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.workers import BlackboardEntry


# ID: dcf0f813-84ed-4e3f-89da-8bfa2e35e9ec
def test_BlackboardEntry():
    # Verify the declarative table metadata and column contract without any DB I/O.
    assert BlackboardEntry.__tablename__ == "blackboard_entries"
    assert BlackboardEntry.__table_args__ == ({"schema": "core"},)

    table = BlackboardEntry.__table__
    for column_name in (
        "id",
        "worker_uuid",
        "entry_type",
        "phase",
        "status",
        "subject",
        "payload",
        "claimed_by",
        "claimed_at",
        "resolved_at",
        "created_at",
        "updated_at",
    ):
        assert column_name in table.columns

    assert table.columns["id"].primary_key is True
    assert table.columns["worker_uuid"].nullable is False
    assert table.columns["entry_type"].nullable is False
    assert table.columns["phase"].nullable is False
    assert table.columns["subject"].nullable is False

    # Happy-path construction of an entry object without touching a database session.
    entry_uuid = uuid.uuid4()
    worker_uuid = uuid.uuid4()
    entry = BlackboardEntry(
        id=entry_uuid,
        worker_uuid=worker_uuid,
        entry_type="report",
        phase="runtime",
        status="open",
        subject="coordination",
        payload={"message": "hello"},
    )

    assert entry.id == entry_uuid
    assert entry.worker_uuid == worker_uuid
    assert entry.entry_type == "report"
    assert entry.phase == "runtime"
    assert entry.status == "open"
    assert entry.subject == "coordination"
    assert entry.payload == {"message": "hello"}
