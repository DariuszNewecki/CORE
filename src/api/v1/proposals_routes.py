# src/api/v1/proposals_routes.py

"""
Proposals API endpoints (ADR-054 Phase 1).

Surfaces the core.autonomous_proposals state machine over HTTP so the
CLI (and other governor-direct clients) can migrate off direct
`will.*` / `shared.*` imports. The semantics — approval authority
closed-set, claim sentinel, dry-run vs write — are unchanged from the
CLI path; this module is a thin translation layer.

CONSTITUTIONAL:
- Session access goes through api.dependencies.get_api_session only.
- Domain construction (Proposal/ProposalScope + compute_risk) and
  ProposalExecutor invocation route through the will.governance.
  proposal_runner facade (ADR-049 D1 architectural-debt closure, #771) —
  mirroring the fix_runner / sync_runner pattern the /fix and /sync
  surfaces use. Read/lifecycle endpoints delegate to ProposalService /
  ConsequenceLogService facades.
- CoreContext is read from request.app.state.core_context — never
  constructed in routes.

GOVERNOR GATE (ADR-132 D10.11 step 4): approve, reject, execute and create
need the governor on CORE's Unix socket; approve is stamped from that
identity (D10.4). Submitting a producer's change (ADR-168) needs a producer
or the governor identified on the Unix socket, and the producer recorded is
that account, never the request's word (review M2: over TCP any local
account could name any producer and fill the governor's queue). Reading
proposals is open.
"""

from __future__ import annotations

import asyncio
from typing import Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import (
    CallerPrincipal,
    ConsequenceLogDep,
    caller_principal,
    get_api_session,
    require_governor,
    require_identified_producer,
)
from api.v1.schemas import (
    GovernanceChainResponse,
    ProposalResponse,
    SubmitChangeResponse,
)
from shared.context import CoreContext
from shared.infrastructure.background_pause import paused_notice
from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from shared.logger import getLogger
from will.autonomy.goal_proposal_reasons import planner_reasons
from will.autonomy.outdated_change import (
    list_notices,
    proposal_notice,
    recently_failed,
)
from will.autonomy.proposal import ProposalStatus
from will.autonomy.proposal_service import ProposalService
from will.autonomy.proposal_state_manager import ProposalNotFoundError
from will.governance.proposal_runner import (
    create_and_score_proposal,
    execute_proposal_direct,
)


logger = getLogger(__name__)


# API claimer sentinel for governor-direct execution paths invoked over HTTP.
# Mirrors the ADR-017 D4 pattern: governor-direct execution paths get a stable
# sentinel so claimed_by lineage is queryable per surface.
API_CLAIMER_UUID: Final[UUID] = UUID("00000000-0000-0000-0000-000000000002")


# The one human approver principal (governor redesign 2026-10-12).
GOVERNOR_PRINCIPAL = "governor"

ROUTER_EXPOSURE = "user-facing"
router = APIRouter(prefix="/proposals")

INTENTIONALLY_UNGATED: dict[str, str] = {
    "submit_change": (
        "Producer submission (ADR-168 Amendment 2026-10-10): the coding "
        "assistant's submit_change records a PENDING proposal only, after "
        "CORE re-reads the validation run that binds the patch. It never "
        "approves or executes; approve_proposal (governor, Unix socket) is "
        "the only way a submission lands."
    ),
}


# ID: 5103629b-96d2-4c2c-8217-df99555ed221
class ApproveRequest(BaseModel):
    """Body for POST /proposals/{id}/approve.

    The server writes `approved_by` and `approval_authority` from the
    caller's verified identity (ADR-132 D10.4); neither is taken from the
    body. An `approval_authority` sent anyway must equal the server's value.
    """

    approval_authority: str | None = None


# ID: 3a74ddce-87c2-4528-a2f4-5ec68d171ea0
class RejectRequest(BaseModel):
    """Body for POST /proposals/{id}/reject.

    `fix_wrong`: the finding is real, this fix is not wanted.
    `finding_wrong`: the finding is not a problem; do not report it again.
    """

    reason: str
    disposition: Literal["fix_wrong", "finding_wrong"] = "fix_wrong"


# ID: 57020012-ad90-461f-98d3-50f565b65294
class ExecuteRequest(BaseModel):
    """Body for POST /proposals/{id}/execute."""

    write: bool = False


# ID: d4145757-53bd-44ac-adb1-ca6eef989902
class SubmitChangeRequest(BaseModel):
    """Body for POST /proposals/submit (ADR-168 Amendment 2026-10-10).

    A producer's change not born from a finding: the patch, the id of the
    general-mode ``assisted.validate_diff`` run that cleared it (CORE re-reads
    that run; the caller's word is never the verdict), and who and why.
    """

    patch: str
    validation_run_id: str
    goal: str
    anchor_kind: str
    anchor_refs: list[str]
    # The caller's own name for itself; the recorded producer is the
    # socket-identified account (see recorded_producer).
    producer: str | None = None
    retires: list[str] = []


# ID: 0e5b9c27-4a81-4f36-9d2e-6c1a8f3b7d54
def recorded_producer(account: str, claimed: str | None) -> str:
    """The producer stamped on a submission: the identified account, with the
    caller's own label kept beside it when it differs."""
    if not claimed or claimed == account:
        return account
    return f"{account} as {claimed}"


# ID: 71caa34a-1661-4178-b982-626bff254539
class CreateProposalRequest(BaseModel):
    """Body for POST /proposals.

    `write=False` is a dry-run: server builds the Proposal and computes
    risk but does not persist. `write=True` persists via
    ProposalService.create.
    """

    goal: str
    actions: list[dict] = []
    files: list[str] = []
    created_by: str = "cli_operator"
    write: bool = True
    # ADR-168 Amendment 2026-10-10 A2 — required to submit: what the change
    # is anchored to (finding | issue | adr | governor_request), who wrote
    # it, and what it retires.
    anchor_kind: str | None = None
    anchor_refs: list[str] = []
    producer: str | None = None
    retires: list[str] = []


@router.post(
    "/submit",
    status_code=201,
    response_model=SubmitChangeResponse,
    summary="Submit a producer's validated change as a pending proposal",
    description=(
        "One way in for a change not born from a finding (ADR-168 Amendment "
        "2026-10-10). The patch must have cleared a general-mode "
        "`assisted.validate_diff` run (dispatched via `POST /fix/run/{fix_id}`), "
        "which CORE re-reads. CORE answers step 0 (what it retires, related "
        "decisions, similar existing code) and creates a PENDING proposal "
        "carrying the anchor, problem owner (the governor) and producer. "
        "Only on CORE's Unix socket, from an account bound to a producer or the "
        "governor; the producer recorded is that account (403 otherwise). "
        "Approval is always required; this route never approves. 422 when the "
        "run does not bind the patch or the submission is malformed."
    ),
)
# ID: 1ea37180-f337-40c5-aa43-2283da29e563
async def submit_change(
    payload: SubmitChangeRequest,
    principal: CallerPrincipal = caller_principal,
) -> dict:
    """Route a producer's validated change to the Will-layer submission service."""
    account = require_identified_producer(principal)
    from shared.models.validated_remediation_candidate import (
        CandidateConstructionError,
    )
    from will.autonomy.producer_submission import (
        ProducerSubmissionError,
        submit_producer_change,
    )

    try:
        return await submit_producer_change(
            patch=payload.patch,
            validation_run_id=payload.validation_run_id,
            goal=payload.goal,
            anchor_kind=payload.anchor_kind,
            anchor_refs=payload.anchor_refs,
            producer=recorded_producer(account, payload.producer),
            retires=payload.retires,
            created_by="api.proposals_submit",
        )
    except (ProducerSubmissionError, CandidateConstructionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "",
    status_code=201,
    summary="Create a proposal",
    dependencies=[require_governor],
    description=(
        "Build a proposal from a goal + action sequence, compute its risk, "
        "and (when `write=true`) persist it via ProposalService. With "
        "`write=false` (default) the proposal is constructed and "
        "risk-scored in-memory but NOT written to the database — useful for "
        "dry-run validation. Returns the proposal's `to_dict()` shape either way. "
        "A malformed proposal (no action, an unknown action, no declared file, "
        "no anchor or producer) is refused with 422 and never persisted."
    ),
)
# ID: 9704145a-25f5-460c-81a9-fe1fa0b47d68
async def create_proposal(
    payload: CreateProposalRequest,
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Create a new proposal.

    Validates the action sequence, computes risk, and (when write=True)
    persists via ProposalService.create. Returns the proposal's
    `to_dict()` representation either way; in dry-run mode the row
    is not flushed to the database. Domain construction + scoring lives
    in the will.governance.proposal_runner facade (#771).
    """
    result = await create_and_score_proposal(
        session,
        goal=payload.goal,
        actions=payload.actions,
        files=payload.files,
        created_by=payload.created_by,
        write=payload.write,
        anchor_kind=payload.anchor_kind,
        anchor_refs=payload.anchor_refs,
        producer=payload.producer,
        retires=payload.retires,
    )
    if not result["ok"]:
        raise HTTPException(status_code=422, detail=result["errors"])
    return result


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


@router.post(
    "/{proposal_id}/approve",
    summary="Approve a pending proposal",
    dependencies=[require_governor],
    description=(
        "Approve a proposal awaiting governance review. Only the governor, on "
        "CORE's Unix socket, may call it (403 otherwise). The server stamps "
        "`approved_by` (the governor's OS account) and `approval_authority` "
        "(`principal.governor`); a body `approval_authority` must equal it "
        "(400 otherwise). `notice` is null, or says that background work is "
        "paused, why, and how to resume it: the approval stands and waits. "
        "Returns 404 if the proposal doesn't exist; 400 if the "
        "proposal is in a non-approvable state, or if another commit landed "
        "after its change was checked, so that it could not run."
    ),
)
# ID: 499722f9-8c4c-4d04-99b2-aed56329c592
async def approve_proposal(
    proposal_id: str,
    payload: ApproveRequest,
    user: dict = require_governor,
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Approve a pending proposal, stamped from the verified caller (ADR-132 D10.4)."""
    # One approver principal (2026-10-12); the OS account is kept beside it.
    approved_by = GOVERNOR_PRINCIPAL
    approved_by_original = user["sub"]
    approval_authority = user["principal"]
    if payload.approval_authority not in (None, approval_authority):
        raise HTTPException(
            status_code=400,
            detail=(
                f"approval_authority {payload.approval_authority!r} does not match "
                f"the caller's verified authority {approval_authority!r}"
            ),
        )
    service = ProposalService(session)
    proposal = await service.get(proposal_id)
    if proposal is not None and proposal.status is ProposalStatus.PENDING:
        outdated = await asyncio.to_thread(proposal_notice, proposal)
        if outdated:
            raise HTTPException(status_code=400, detail=f"Not approved. {outdated}")
    try:
        await service.approve(
            proposal_id,
            approved_by=approved_by,
            approval_authority=approval_authority,
            approved_by_original=approved_by_original,
        )
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "ok": True,
        "proposal_id": proposal_id,
        "status": ProposalStatus.APPROVED.value,
        "approved_by": approved_by,
        "approved_by_original": approved_by_original,
        "approval_authority": approval_authority,
        "notice": await asyncio.to_thread(
            paused_notice, BootstrapRegistry.get_repo_path()
        ),
    }


@router.post(
    "/{proposal_id}/reject",
    summary="Reject a proposal",
    dependencies=[require_governor],
    description=(
        "Reject a proposal with a reason; CORE does not propose the same fix "
        "again. `disposition` says what was wrong. `fix_wrong` (default): the "
        "findings behind it go to the governor inbox with the reason, counted "
        "in `revived_count`. `finding_wrong`: they are suppressed, so the same "
        "rule on the same file is not reported to the daemon again; their ids "
        "are in `suppressed_finding_ids`, and POST /v1/findings/{id}/resolve "
        "undoes it. Returns 404 if the proposal doesn't exist."
    ),
)
# ID: 5c3091dd-b88f-4ebf-8de5-285f24f90ef8
async def reject_proposal(
    proposal_id: str,
    payload: RejectRequest,
    user: dict = require_governor,
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Reject a proposal: the fix is wrong, or the finding is (#920)."""
    service = ProposalService(session)
    revived_count = 0
    suppressed: list[str] = []
    try:
        if payload.disposition == "finding_wrong":
            suppressed = await service.reject_finding_wrong(
                proposal_id,
                reason=payload.reason,
                resolved_by=GOVERNOR_PRINCIPAL,
                resolved_by_original=user["sub"],
                resolution_authority=user["principal"],
            )
        else:
            revived_count = await service.reject(proposal_id, reason=payload.reason)
    except ProposalNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "ok": True,
        "proposal_id": proposal_id,
        "status": ProposalStatus.REJECTED.value,
        "reason": payload.reason,
        "disposition": payload.disposition,
        "revived_count": revived_count,
        "suppressed_finding_ids": suppressed,
    }


@router.post(
    "/{proposal_id}/execute",
    summary="Execute an approved proposal",
    dependencies=[require_governor],
    description=(
        "Execute an approved proposal as a governor-direct override. "
        'Defaults to dry-run; pass `{"write": true}` to apply changes. '
        "The proposal must be in approved status; ProposalExecutor manages "
        "its own session lifecycle."
    ),
)
# ID: aaa55146-21cc-4945-bb2e-d0e083dfd6ff
async def execute_proposal(
    proposal_id: str,
    payload: ExecuteRequest,
    request: Request,
) -> dict:
    """Execute an approved proposal (governor-direct override).

    Defaults to dry-run; pass `{"write": true}` to apply changes.
    ProposalExecutor manages its own session via service_registry, so
    no get_api_session dependency is required here. Executor invocation
    routes through the will.governance.proposal_runner facade (#771).
    """
    core_context: CoreContext = request.app.state.core_context
    return await execute_proposal_direct(
        core_context,
        proposal_id=proposal_id,
        claimer=API_CLAIMER_UUID,
        write=payload.write,
    )
