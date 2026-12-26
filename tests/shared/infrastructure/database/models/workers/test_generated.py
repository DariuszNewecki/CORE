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
