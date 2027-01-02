# tests/api/v1/test_waiting_routes.py
"""GET /v1/waiting: one list of everything that waits for the governor."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_api_session, get_order_story_service
from api.v1 import waiting_routes


SHA = "c" * 40


def _finding(**changes: Any) -> dict[str, Any]:
    return {
        "id": "f1",
        "subject": "python::a.rule::src/a.py",
        "payload": {"message": "Too long", "file_path": "src/a.py"},
        "created_at": "2027-01-01T10:00:00+00:00",
        "status": "indeterminate",
        "copies": 2,
        "for_lane": True,
        **changes,
    }


def _proposal(name: str, hour: int) -> Any:
    return SimpleNamespace(
        proposal_id=name,
        goal=f"Do {name}",
        created_at=datetime(2027, 1, 1, hour, tzinfo=UTC),
        created_by="order",
        risk=None,
        scope=SimpleNamespace(files=["src/b.py"]),
    )


class _World:
    """The four sources, all empty, and what the route answers."""

    def __init__(self, tmp_path: Path) -> None:
        self.lane, self.proposals = AsyncMock(), AsyncMock()
        self.orders, self.session = AsyncMock(), AsyncMock()
        self.lane.list_governor_inbox.return_value = []
        self.pages([])
        self.orders.list_waiting.return_value = []
        self.status = tmp_path / "status.json"
        self.pipeline(state="idle")

    def pages(self, *pages: list[Any]) -> None:
        last = len(pages) - 1
        self.proposals.list_pending_approval_paginated.side_effect = [
            (page, n < last, f"after {n}" if n < last else None)
            for n, page in enumerate(pages)
        ]

    def pipeline(self, **status: Any) -> None:
        at = datetime.now(UTC).isoformat()
        self.status.write_text(json.dumps({"at": at, **status}))

    def get(self) -> dict[str, Any]:
        app = FastAPI()
        app.include_router(waiting_routes.router, prefix="/v1")
        app.dependency_overrides[get_order_story_service] = lambda: self.orders
        app.dependency_overrides[get_api_session] = lambda: self.session
        answer = TestClient(app).get("/v1/waiting")
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _World:
    world = _World(tmp_path)
    monkeypatch.setattr(waiting_routes, "LaneService", lambda: world.lane)
    monkeypatch.setattr(waiting_routes, "ProposalService", lambda _: world.proposals)
    monkeypatch.setattr(waiting_routes, "PIPELINE_STATUS", world.status)
    (tmp_path / "core").touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setenv("CORE_API_UDS", "/run/api.sock")
    return world


def _source(answer: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(s for s in answer["sources"] if s["kind"] == kind)


def test_nothing_waits(world: _World) -> None:
    answer = world.get()
    assert (answer["count"], answer["items"], answer["complete"]) == (0, [], True)
    assert answer["counts"] == {"finding": 0, "proposal": 0, "order": 0, "promotion": 0}
    assert all(s["readable"] and s["reason"] is None for s in answer["sources"])
    assert len(answer["not_included"]) == 3


def test_every_kind_the_oldest_first(world: _World) -> None:
    world.lane.list_governor_inbox.return_value = [_finding()]
    world.pages([_proposal("p1", 9)])
    world.orders.list_waiting.return_value = [
        {"run_id": "o1", "order": "Fix it", "asked_at": "2027-01-01T08:00:00+00:00",
         "certain": True}
    ]  # fmt: skip
    world.pipeline(state="waiting for approval", waiting_on=[SHA])
    answer = world.get()
    assert [i["kind"] for i in answer["items"]] == [
        "order", "proposal", "finding", "promotion",
    ]  # fmt: skip
    assert answer["counts"] == {"finding": 1, "proposal": 1, "order": 1, "promotion": 1}
    assert (answer["count"], answer["complete"]) == (4, True)
    order, proposal, finding, promotion = answer["items"]

    assert order["title"] == "Go or no? Fix it"
    assert order["act"]["command"] is order["act"]["link"] is None
    assert "terminal" in order["act"]["reason"]

    folder = world.status.parent
    assert proposal["act"]["command"] == (
        f"CORE_API_URL=unix:///run/api.sock {folder}/core proposals approve p1"
    )
    assert proposal["details"]["files"] == ["src/b.py"]

    assert finding["title"] == "Too long (src/a.py)"
    assert "core-admin workers resolve f1" in finding["act"]["command"]
    assert finding["details"]["copies"] == 2
    world.lane.list_governor_inbox.assert_awaited_once_with(limit=None)

    assert promotion["id"] == SHA
    assert promotion["since"] is None
    assert promotion["since_reason"]
    assert promotion["act"]["link"].startswith("https://github.com/")


def test_a_finding_waits_since_it_was_handed_over(world: _World) -> None:
    handed = "2027-01-01T11:00:00Z"
    world.lane.list_governor_inbox.return_value = [
        _finding(payload={"delegation": {"delegated_at": handed}}),
        _finding(id="f2", payload={"delegation": {"delegated_at": "soon"}}),
        _finding(id="f3", payload={}, created_at=None),
    ]
    items = world.get()["items"]
    assert [(i["id"], i["since"]) for i in items] == [
        ("f2", "2027-01-01T10:00:00+00:00"), ("f1", handed), ("f3", None),
    ]  # fmt: skip
    assert items[0]["title"] == "python::a.rule::src/a.py"


def test_every_page_of_proposals(world: _World) -> None:
    # A page can be empty although more follow: the gate leaves proposals out.
    world.pages([_proposal("p1", 9)], [], [_proposal("p2", 8)])
    assert [i["id"] for i in world.get()["items"]] == ["p2", "p1"]
    calls = world.proposals.list_pending_approval_paginated.await_args_list
    assert [c.kwargs["after_cursor"] for c in calls] == [None, "after 0", "after 1"]


def test_without_core_cli_there_is_no_command(world: _World) -> None:
    (world.status.parent / "core").unlink()
    world.pages([_proposal("p1", 9)])
    act = world.get()["items"][0]["act"]
    assert act["command"] is None
    assert "core-cli" in act["reason"]


def test_an_order_that_may_have_stopped_says_so(world: _World) -> None:
    world.orders.list_waiting.return_value = [
        {"run_id": "o1", "order": None, "asked_at": "2027-01-01T08:00:00+00:00",
         "certain": False}
    ]  # fmt: skip
    item = world.get()["items"][0]
    assert "CORE cannot tell" in item["title"]
    assert item["details"] == {"order": None, "certain": False}


@pytest.mark.parametrize("kind", ["finding", "proposal", "order", "promotion"])
def test_an_unreadable_source_is_named_and_the_others_stay(
    world: _World, kind: str
) -> None:
    world.lane.list_governor_inbox.return_value = [_finding()]
    world.pages([_proposal("p1", 9)])
    broken = RuntimeError("a secret")
    if kind == "finding":
        world.lane.list_governor_inbox.side_effect = broken
    elif kind == "proposal":
        world.proposals.list_pending_approval_paginated.side_effect = broken
    elif kind == "order":
        world.orders.list_waiting.side_effect = broken
    else:
        world.status.unlink()
    answer = world.get()
    assert answer["complete"] is False
    assert [s["kind"] for s in answer["sources"] if not s["readable"]] == [kind]
    assert _source(answer, kind)["reason"]
    assert "secret" not in json.dumps(answer)
    others = {"finding", "proposal"} - {kind}
    assert {i["kind"] for i in answer["items"]} == others
    # The next source reads in the same transaction.
    assert world.session.rollback.await_count == (kind in ("proposal", "order"))


def test_an_installation_without_core_pipeline(
    world: _World, monkeypatch: pytest.MonkeyPatch
) -> None:
    absent = world.status.parent / "none" / "status.json"
    monkeypatch.setattr(waiting_routes, "PIPELINE_STATUS", absent)
    answer = world.get()
    assert answer["complete"] is True
    assert "no core-pipeline" in _source(answer, "promotion")["reason"]


def test_it_only_reads() -> None:
    methods = {m for route in waiting_routes.router.routes for m in route.methods}
    assert methods == {"GET"}
