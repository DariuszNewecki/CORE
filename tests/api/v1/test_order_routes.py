# tests/api/v1/test_order_routes.py
"""GET /v1/orders and GET /v1/orders/{run_id}."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_api_session, get_order_story_service
from api.v1 import order_routes
from body.services.order_story import order_summary, tell_order_story


RID = "03710f41-421a-48f3-b106-3b397a9ab8f9"


@pytest.fixture
def service() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def client(service: AsyncMock) -> TestClient:
    app = FastAPI()
    app.include_router(order_routes.router, prefix="/v1")
    app.state.core_context = SimpleNamespace(git_service="the clone")
    app.dependency_overrides[get_order_story_service] = lambda: service
    app.dependency_overrides[get_api_session] = lambda: "the session"
    return TestClient(app)


def test_the_list(client: TestClient, service: AsyncMock) -> None:
    line = order_summary(
        run_id=RID, order="Fix it", started_at=None, outcome=None, proposal_status=None
    )
    service.list_orders.return_value = [line]
    answer = client.get("/v1/orders")
    assert answer.status_code == 200
    assert answer.json() == {"count": 1, "orders": [line]}
    service.list_orders.assert_awaited_once_with(20, "the session")


@pytest.mark.parametrize("limit", [0, 101])
def test_the_list_has_a_limit(
    client: TestClient, service: AsyncMock, limit: int
) -> None:
    assert client.get(f"/v1/orders?limit={limit}").status_code == 422
    service.list_orders.assert_not_awaited()


def test_the_story(client: TestClient, service: AsyncMock) -> None:
    entry = {
        "subject": f"goal_run.{RID}.advice",
        "payload": {"run_id": RID, "no_advice": "no advice: nobody to ask"},
        "created_at": "2027-01-01T13:00:00+00:00",
    }
    story = tell_order_story(RID, [entry], None, None)
    service.get_story.return_value = story
    answer = client.get(f"/v1/orders/{RID.upper()}")
    assert answer.status_code == 200
    assert answer.json() == story
    service.get_story.assert_awaited_once_with(RID, "the session", "the clone")


def test_an_unknown_run_or_one_that_is_not_an_order(
    client: TestClient, service: AsyncMock
) -> None:
    service.get_story.return_value = None
    assert client.get(f"/v1/orders/{RID}").status_code == 404


@pytest.mark.parametrize("bad", ["%25", "abc", RID[:-1] + "%25", RID[:-1] + "_"])
def test_a_malformed_id_reaches_no_query(
    client: TestClient, service: AsyncMock, bad: str
) -> None:
    assert client.get(f"/v1/orders/{bad}").status_code == 422
    service.get_story.assert_not_awaited()


def test_the_routes_only_read() -> None:
    assert {m for route in order_routes.router.routes for m in route.methods} == {"GET"}
