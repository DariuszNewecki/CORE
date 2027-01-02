# src/api/v1/waiting_routes.py
"""
One list of everything that waits for the governor (CORE-REQ-004, #1580).

Read-only and open to every caller, like the lists it is made of. Nothing is
defined here: each source says itself what waits, and ``will.autonomy.
waiting_list`` puts them together. Orders come through api.dependencies, no Body
import here (architecture.api.no_body_bypass).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import OrderStoryDep, get_api_session
from api.governor_command import approve_command, close_command
from api.v1.schemas import WaitingListResponse
from shared.config import settings
from shared.infrastructure.pipeline_status import PIPELINE_STATUS, promotions_waiting
from will.autonomy.lane_service import LaneService
from will.autonomy.proposal_service import ProposalService
from will.autonomy.waiting_list import (
    Source,
    finding_item,
    order_item,
    promotion_item,
    proposal_item,
    read_source,
    waiting_list,
)


ROUTER_EXPOSURE = "user-facing"
router = APIRouter(prefix="/waiting")

Items = list[dict[str, Any]]


@router.get(
    "",
    response_model=WaitingListResponse,
    summary="List everything that waits for the governor",
    description=(
        "Findings in the inbox, proposals to approve, orders that ask for go or no, "
        "and promotions to approve, the oldest first; items without a time come "
        "last. `act` says what to do: a command to paste in the governor's account, "
        "or a link. `complete` is false when a source could not be read; `sources` "
        "says which and why, and the other sources are still listed. `not_included` "
        "names what also waits for the governor and is not in this list."
    ),
)
# ID: efdd3e75-e69f-42d7-941b-3b53d6077d3d
async def list_waiting(
    orders: OrderStoryDep,
    session: AsyncSession = Depends(get_api_session),
) -> dict[str, Any]:
    """List what waits for the governor."""

    async def _findings() -> Items:
        found = await LaneService().list_governor_inbox(limit=None)
        return [finding_item(one, close_command(one["id"])) for one in found]

    async def _proposals() -> Items:
        return await _every_page(ProposalService(session))

    async def _orders() -> Items:
        return [order_item(order) for order in await orders.list_waiting(session)]

    return waiting_list(
        [
            await read_source("finding", _findings),
            await _from_session(session, "proposal", _proposals),
            await _from_session(session, "order", _orders),
            await asyncio.to_thread(_promotions),
        ]
    )


async def _every_page(service: ProposalService) -> Items:
    items: Items = []
    after: str | None = None
    while True:
        ready, more, after = await service.list_pending_approval_paginated(
            after_cursor=after
        )
        items += [proposal_item(p, approve_command(p.proposal_id)) for p in ready]
        if not more or after is None:
            return items


async def _from_session(
    session: AsyncSession, kind: str, read: Callable[[], Awaitable[Items]]
) -> Source:
    """A failed query spoils the session's transaction: end it, so that the next
    source can still be read."""
    source = await read_source(kind, read)
    if source.problem:
        with suppress(Exception):
            await session.rollback()
    return source


def _promotions() -> Source:
    found = promotions_waiting(PIPELINE_STATUS, datetime.now(UTC))
    link = (
        f"https://github.com/{settings.CORE_GITHUB_REPO}/pulls"
        "?q=is%3Apr+is%3Aopen+base%3Alive"
    )
    return Source(
        "promotion",
        [promotion_item(commit, link) for commit in found.commits],
        found.problem,
        found.note,
    )
