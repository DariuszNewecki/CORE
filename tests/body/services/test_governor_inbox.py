"""One inbox (#1713, #1782): every screen has the same list, on a database."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from api.v1.lane_routes import list_delegated_findings
from body.services.blackboard_service import BlackboardService
from body.services.governor_inbox import GOVERNOR_INBOX_SQL
from body.services.health_log_service import HealthLogService
from body.services.service_registry import service_registry
from cli.resources.runtime.status import _inbox_lines
from shared.infrastructure.database.session_manager import get_session
from will.autonomy.lane_service import LaneService


pytestmark = pytest.mark.integration

_ALARM = "log.partition_archival.failed"
_RETURNING = "python::coherence.incoherence::a.rule::12345678"
_FAILURE = "python::test.runner.failure::tests/a.py::tests/a.py::test_a"
_WORKER = str(uuid.uuid4())


@pytest.fixture(autouse=True)
async def _registered() -> None:
    service_registry.prime(get_session)
    async with get_session() as session:
        await session.execute(
            text(
                "INSERT INTO core.worker_registry"
                " (worker_uuid, worker_name, worker_class, phase)"
                " VALUES (:w, 'inbox test', 'sensing', 'audit')"
                " ON CONFLICT (worker_uuid) DO NOTHING"
            ),
            {"w": _WORKER},
        )
        await session.commit()


async def _post(
    subject: str,
    status: str,
    *,
    mechanism: str = "human",
    hours_ago: int = 0,
    **payload: str,
) -> str:
    async with get_session() as session:
        row = await session.execute(
            text(
                "INSERT INTO core.blackboard_entries"
                " (worker_uuid, entry_type, phase, subject, status,"
                "  resolution_mechanism, payload, created_at, last_seen_at)"
                " VALUES (:w, 'finding', 'audit', :s, :st, :m, CAST(:p AS jsonb),"
                "  now() - make_interval(hours => :h),"
                "  now() - make_interval(hours => :h)) RETURNING id::text"
            ),
            {
                "w": _WORKER,
                "s": subject,
                "st": status,
                "m": mechanism,
                "p": json.dumps(payload),
                "h": hours_ago,
            },
        )
        await session.commit()
        return str(row.scalar_one())


async def _status(entry_id: str) -> str:
    async with get_session() as session:
        return str(
            await session.scalar(
                text("SELECT status FROM core.blackboard_entries WHERE id::text = :i"),
                {"i": entry_id},
            )
        )


async def _numbers() -> list[int]:
    """The health log, the dashboard, the API and `runtime status`."""
    async with get_session() as session:
        dashboard = (await session.execute(text(GOVERNOR_INBOX_SQL))).one()
    answer = await list_delegated_findings(limit=10000)
    lines = [x for x in _inbox_lines(answer["findings"]) if x.startswith("  [bold]")]
    return [
        (await HealthLogService().collect_system_state())["governor_inbox"],
        dashboard.governor_inbox,
        answer["count"],
        len(lines),
    ]


async def test_every_screen_has_the_same_number() -> None:
    [before] = set(await _numbers())
    await _post(_ALARM, "open")
    await _post(_RETURNING, "claimed", file_path="src/a.py")
    await _post(_FAILURE, "indeterminate", source_file="src/a.py")
    await _post(_FAILURE, "indeterminate", source_file="src/a.py")
    await _post("closed.alarm", "resolved")
    await _post("python::a.rule::src/a.py", "open", mechanism="reaudit")

    assert await _numbers() == [before + 3] * 4


async def test_an_item_says_for_whom_it_is_and_how_to_close_it() -> None:
    await _post(_ALARM, "open")
    first = await _post(_FAILURE, "indeterminate", hours_ago=2, source_file="src/a.py")
    await _post(_FAILURE, "indeterminate", source_file="src/a.py")

    answer = await list_delegated_findings(limit=1000)
    items = {i["subject"]: i for i in answer["findings"]}
    assert (items[_ALARM]["for_lane"], items[_ALARM]["copies"]) == (False, 1)
    assert (items[_FAILURE]["for_lane"], items[_FAILURE]["copies"]) == (True, 2)
    assert items[_FAILURE]["id"] == first
    assert f"workers resolve {first} " in items[_FAILURE]["close_command"]


async def test_the_lane_never_gives_out_an_alarm_or_a_returning_fault() -> None:
    alarms = [
        await _post(_ALARM, "open", hours_ago=9),
        await _post(_RETURNING, "open", hours_ago=9, file_path="src/a.py"),
        await _post("daemon.stale_code", "indeterminate", hours_ago=9),
    ]
    work = await _post(_FAILURE, "indeterminate", source_file="src/a.py")
    lane = LaneService()

    assert [f["id"] for f in await lane.list_delegated_findings(1000)] == [work]
    handed_out = await lane.next_delegated_finding()
    assert handed_out is not None and handed_out["id"] == work
    for alarm in alarms:
        assert await lane.get_delegated_finding(alarm) is None
        assert not await lane.claim_delegated_finding(alarm, "an agent")
    assert await lane.claim_delegated_finding(work, "an agent")


@pytest.mark.parametrize("status", ["open", "claimed", "indeterminate"])
async def test_the_governor_closes_a_subject_with_one_command(status: str) -> None:
    named = await _post(_FAILURE, status)
    copies = [await _post(_FAILURE, "indeterminate") for _ in range(3)]
    other = await _post(_ALARM, "open")
    machine = await _post(_FAILURE, "open", mechanism="reaudit")

    closed = await BlackboardService().resolve_indeterminate_entry(
        named,
        "done",
        resolved_by="governor",
        resolution_authority="principal.governor",
    )

    assert closed == 4
    assert {await _status(i) for i in (named, *copies)} == {"resolved"}
    assert await _status(other) == await _status(machine) == "open"


async def test_an_ordinary_open_finding_is_not_closed_by_that_command() -> None:
    machine = await _post(_FAILURE, "open", mechanism="reaudit")
    waiting = await _post(_FAILURE, "indeterminate")
    closed = await BlackboardService().resolve_indeterminate_entry(
        machine,
        "done",
        resolved_by="governor",
        resolution_authority="principal.governor",
    )
    assert closed == 0
    assert await _status(waiting) == "indeterminate"


async def test_what_waits_for_the_governor_is_not_stale() -> None:
    alarm = await _post(_ALARM, "open", hours_ago=50)
    stuck = await _post(
        "python::x::src/a.py", "open", mechanism="reaudit", hours_ago=50
    )
    stale = json.dumps(await _stale_entries(), default=str)
    assert stuck in stale
    assert alarm not in stale


async def _stale_entries() -> object:
    return await BlackboardService().fetch_stale_entries()
