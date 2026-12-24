# src/api/v1/proposals_read_routes.py

"""
Read-only proposals API endpoints: list, fetch one, governance chain.

Open to every caller; nothing here changes a proposal. The routes that do
(submit, create, approve, reject, execute) are in proposals_routes.py.

CONSTITUTIONAL:
- Session access goes through api.dependencies.get_api_session only.
- Reads delegate to the ProposalService / ConsequenceLogService facades.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import ConsequenceLogDep, get_api_session
from api.v1.schemas import GovernanceChainResponse, ProposalResponse
from will.autonomy.goal_proposal_reasons import planner_reasons
from will.autonomy.outdated_change import (
    list_notices,
    proposal_notice,
    recently_failed,
)
from will.autonomy.proposal import ProposalStatus
from will.autonomy.proposal_service import ProposalService


ROUTER_EXPOSURE = "user-facing"
router = APIRouter(prefix="/proposals")


@router.get(
    "",
    summary="List proposals",
    description=(
        "List proposals, optionally filtered by `status`. When `status` is "
        "omitted, returns proposals awaiting approval. `limit` is capped at 500. "
        "Pass `after=<next_cursor>` from a previous response to advance the page. "
        "F-34 (web dashboard) consumes this endpoint to render the proposal queue. "
        "`notices` names each change that can no longer run because another commit "
        "landed first, with what to do next; without `status` it also names "
        "approved ones that failed for that reason in the last 72 hours."
    ),
)
# ID: b6575d68-b902-4071-8497-76b053430fec
async def list_proposals(
    status: str | None = Query(None, description="ProposalStatus value to filter by."),
    limit: int = Query(50, ge=1, le=500),
    after: str | None = Query(
        None, description="Keyset cursor from a previous response."
    ),
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """List proposals, optionally filtered by status.

    When `status` is omitted, returns proposals awaiting approval.
    Returns `has_more` and `next_cursor` for keyset pagination.
    """
    service = ProposalService(session)
    failed: list = []

    if status is None:
        failed = await recently_failed(service)
        (
            proposals,
            has_more,
            next_cursor,
        ) = await service.list_pending_approval_paginated(
            limit=limit, after_cursor=after
        )
    else:
        try:
            parsed = ProposalStatus(status)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid status {status!r}; allowed: "
                    f"{[s.value for s in ProposalStatus]}"
                ),
            ) from exc
        proposals, has_more, next_cursor = await service.list_by_status_paginated(
            parsed, limit=limit, after_cursor=after
        )

    return {
        "count": len(proposals),
        "has_more": has_more,
        "next_cursor": next_cursor,
        "proposals": [p.to_dict() for p in proposals],
        "notices": await asyncio.to_thread(list_notices, [*proposals, *failed]),
    }


@router.get(
    "/{proposal_id}/chain",
    response_model=GovernanceChainResponse,
    summary="Governance chain for a proposal",
    description=(
        "Return the complete governance chain for a proposal: the proposal "
        "itself, every linked finding (detected violations), and the execution "
        "consequence (files changed, git SHAs). `consequence` is null when the "
        "proposal has not yet been executed. Returns 404 if the proposal does "
        "not exist."
    ),
)
# ID: d139934f-6d86-4e67-a9b0-41daba44dfa5
async def get_proposal_chain(
    proposal_id: str,
    svc: ConsequenceLogDep,
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Return the full governance chain for a proposal."""
    chain = await svc.get_chain_for_proposal(proposal_id, session)
    if chain is None:
        raise HTTPException(
            status_code=404,
            detail=f"Proposal not found: {proposal_id}",
        )
    return chain


@router.get(
    "/{proposal_id}",
    response_model=ProposalResponse,
    summary="Fetch a single proposal",
    description=(
        "Return a proposal by `proposal_id`. Returns 404 if no proposal "
        "exists with that id. `notice` is null, or says that the change can no "
        "longer run and what to do next. `planner_reasons` holds, for a proposal "
        "made from a goal, the decisions its planner recorded."
    ),
)
# ID: f99b7ebf-5664-4642-9ac0-500b2fa56216
async def get_proposal(
    proposal_id: str,
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Return a single proposal by id."""
    service = ProposalService(session)
    proposal = await service.get(proposal_id)
    if proposal is None:
        raise HTTPException(
            status_code=404,
            detail=f"Proposal not found: {proposal_id}",
        )
    return {
        **proposal.to_dict(),
        "notice": await asyncio.to_thread(proposal_notice, proposal),
        "planner_reasons": await planner_reasons(proposal),
    }
