"""#1486 — the blackboard history sweep on a real PostgreSQL.

Lives next to the disposable-Postgres fixtures (this directory's conftest).
Loads the current schema, inserts rows of every kind the sweep must tell
apart, runs ``BlackboardService.sweep_terminal_history`` and checks which
rows remain.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from body.services.blackboard_service.blackboard_service import BlackboardService
from body.services.service_registry import ServiceRegistry

from .conftest import SCHEMA_SQL, FreshDatabase


pytestmark = [pytest.mark.integration]

# (label, entry_type, status, subject, age_days, resolution_mechanism)
_ROWS = [
    ("hb_w1_40d", "heartbeat", "resolved", "worker.heartbeat::w1", 40, None),
    ("hb_w1_35d", "heartbeat", "resolved", "worker.heartbeat::w1", 35, None),
    ("hb_w1_1d", "heartbeat", "resolved", "worker.heartbeat::w1", 1, None),
    ("hb_w2_only_50d", "heartbeat", "resolved", "worker.heartbeat::w2", 50, None),
    ("rep_run_40d", "report", "abandoned", "x.run.complete", 40, None),
    ("rep_run_2d", "report", "resolved", "x.run.complete", 2, None),
    ("rep_open_40d", "report", "open", "y.run.complete", 40, None),
    ("rep_open_1d", "report", "resolved", "y.run.complete", 1, None),
    ("thesis_60d", "report", "resolved", "thesis.measures::daily", 60, None),
    ("thesis_50d", "report", "resolved", "thesis.measures::daily", 50, None),
    ("finding_40d", "finding", "resolved", "python::r::f.py", 40, "reaudit"),
    ("finding_1d", "finding", "resolved", "python::r::f.py", 1, "reaudit"),
]
_DELETED = {"hb_w1_40d", "hb_w1_35d", "rep_run_40d"}
_WORKER = "00000000-0000-4000-8000-000000000001"


async def _seed(db: FreshDatabase) -> None:
    await db.load_schema(SCHEMA_SQL)
    # blackboard_entries.worker_uuid references core.worker_registry.
    await db.execute(
        "insert into core.worker_registry (worker_uuid, worker_name, worker_class, phase) "
        f"values ('{_WORKER}', 't', 'T', 'audit')"
    )
    for label, etype, status, subject, age, mech in _ROWS:
        async with db.session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        "insert into core.blackboard_entries "
                        "(worker_uuid, entry_type, phase, status, subject, payload, "
                        " created_at, resolution_mechanism) values "
                        "(cast(:worker as uuid), :etype, 'audit', :status, :subject, "
                        " jsonb_build_object('label', cast(:label as text)), "
                        " now() - make_interval(days => :age), :mech)"
                    ),
                    {
                        "worker": _WORKER,
                        "etype": etype,
                        "status": status,
                        "subject": subject,
                        "label": label,
                        "age": age,
                        "mech": mech,
                    },
                )


async def _labels(db: FreshDatabase) -> set[str]:
    async with db.session_factory() as session:
        rows = await session.execute(
            text("select payload->>'label' from core.blackboard_entries")
        )
        return {r[0] for r in rows}


async def _sweep(db: FreshDatabase, monkeypatch, batch_max: int) -> int:
    monkeypatch.setattr(ServiceRegistry, "session", lambda: db.session_factory())
    return await BlackboardService().sweep_terminal_history(
        entry_types=("heartbeat", "report"),
        ttl_days=30,
        keep_prefixes=("thesis.measures::",),
        batch_max=batch_max,
    )


async def test_deletes_only_old_terminal_history_and_keeps_newest_per_subject(
    fresh_database: FreshDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _seed(fresh_database)

    deleted = await _sweep(fresh_database, monkeypatch, batch_max=1000)

    assert deleted == len(_DELETED)
    assert await _labels(fresh_database) == {r[0] for r in _ROWS} - _DELETED


async def test_batch_max_caps_one_call(
    fresh_database: FreshDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _seed(fresh_database)

    assert await _sweep(fresh_database, monkeypatch, batch_max=1) == 1
    assert len(await _labels(fresh_database)) == len(_ROWS) - 1
