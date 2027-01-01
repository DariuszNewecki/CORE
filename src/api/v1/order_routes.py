# src/api/v1/order_routes.py
"""
Orders API: the list of CORE's orders, and the story of one (CORE-REQ-002, 004).

Read-only and open to every caller, like the proposals it points to. What is
recorded and what is not is decided in Body (``order_story``); it comes through
api.dependencies, no Body import here (architecture.api.no_body_bypass).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import OrderStoryDep, get_api_session
from api.v1.schemas import OrderListResponse, OrderStoryResponse
from shared.context import CoreContext


ROUTER_EXPOSURE = "user-facing"
router = APIRouter(prefix="/orders")


@router.get(
    "",
    response_model=OrderListResponse,
    summary="List orders",
    description=(
        "The newest orders first. An order is a goal that CORE works out into a "
        "proposal; other goal runs are left out. `state` is one word for the whole "
        "order. `no outcome recorded` means that it still runs or that it stopped: "
        "CORE cannot tell which. `notes` says why a field is empty."
    ),
)
# ID: a361dfd3-c91c-4a78-8bf2-23184f77966e
async def list_orders(
    orders: OrderStoryDep,
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_api_session),
) -> dict[str, Any]:
    """List the newest orders."""
    found = await orders.list_orders(limit, session)
    return {"count": len(found), "orders": found}


@router.get(
    "/{run_id}",
    response_model=OrderStoryResponse,
    summary="The story of one order",
    description=(
        "One order from request to release: what was asked, the advice and the "
        "governor's answer, the plan, the independent test, the result and its "
        "cost, the proposal, the commit, and whether the running release contains "
        "it. Each part says whether it is `recorded`, `not yet` there, `did not "
        "happen`, or is `not recorded`. `not_recorded` lists what CORE does not "
        "record. The patch is behind the proposal. 404 for an unknown run and for "
        "one that is not an order."
    ),
)
# ID: 04ca48da-dde3-4f42-b515-567a68e2fe9b
async def get_order(
    run_id: UUID,
    request: Request,
    orders: OrderStoryDep,
    session: AsyncSession = Depends(get_api_session),
) -> dict[str, Any]:
    """Return the story of one order."""
    core_context: CoreContext = request.app.state.core_context
    story = await orders.get_story(str(run_id), session, core_context.git_service)
    if story is None:
        raise HTTPException(status_code=404, detail=f"Order not found: {run_id}")
    return story
