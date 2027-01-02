# src/api/v1/lane_routes.py

"""
Assisted Remediation Lane API endpoints (ADR-109 D1/D5, issue #652).

Surfaces the delegated-finding work queue over HTTP so the external-agent
contract (`core-admin lane`) can read what is waiting for human-gated
remediation. `GET /lane` lists the whole governor inbox, alarms included; the
other routes take only the findings in it that a patch can solve.

This module is intentionally thin: it routes through the Will-layer
LaneService (API → Will), which delegates blackboard reads/writes to Body. It
runs no ActionExecutor work and no direct database access. Per the settled
gate-location decision (#652) the validation gate runs decoupled — the agent
dispatches `assisted.validate_diff` through the general action-run surface
(`POST /fix/run/{fix_id}`), never inside a lane handler. `propose` is
transport-only: privileged re-verification of the named validation run
against `core.fix_runs` (ADR-154 D2) happens in the Body-owned trusted
validation service, reached via LaneService — never in this route.

CONSTITUTIONAL:
- No business logic and no Body bypass: the route routes through LaneService
  (Will), mirroring proposals_routes → ProposalService.
- No direct database access anywhere in this module (ADR-154 D2 moved the
  former `get_api_session` verdict re-read into Body).
"""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Path, Query
from pydantic import BaseModel

from api.dependencies import require_governor
from api.governor_command import close_command
from api.v1.schemas import (
    LaneClaimResponse,
    LaneFindingListResponse,
    LaneFindingWithBundle,
    LaneProposeResponse,
)
from shared.logger import getLogger
from shared.models.validated_remediation_candidate import CandidateConstructionError
from will.autonomy.lane_service import LaneProposeError, LaneService


logger = getLogger(__name__)


ROUTER_EXPOSURE = "user-facing"
router = APIRouter(prefix="/lane")


# ID: 4604947c-4684-4e00-aa14-e37acdf8da67
class ProposeRequest(BaseModel):
    """Body for `POST /lane/{finding_id}/propose`.

    The agent-authored unified diff plus the id of the `assisted.validate_diff`
    run that already cleared it (an `assisted.validate_diff` action dispatched
    via `POST /fix/run/{fix_id}`, tracked in `core.fix_runs`). LaneService
    (via the Body-owned trusted validation service) re-reads that run's
    persisted verdict — it never trusts the caller's word that validation
    passed.
    """

    patch: str
    validation_run_id: str


@router.get(
    "",
    response_model=LaneFindingListResponse,
    summary="List everything that waits for the governor (the inbox)",
    description=(
        "Return every finding that waits for the governor, one item per "
        "subject, oldest first: `resolution_mechanism=human` and not closed, "
        "so alarms too. `for_lane` says whether an item is work for the "
        "Assisted Remediation Lane (ADR-109) or only for the governor; "
        "`/lane/next`, `claim` and `propose` take lane work only. `copies` is "
        "the number of rows of the subject, and `close_command` closes them "
        "all, pasted as it is in the governor's account. The `limit` query param caps the response size."
    ),
)
# ID: 602fbaff-134e-413a-ab19-c8fb9f23aa53
async def list_delegated_findings(
    limit: int = Query(50, ge=1, description="Max items to return."),
) -> dict:
    """List what waits for the governor.

    Routes through LaneService (Will), which reads the one inbox definition
    (``body.services.governor_inbox``). No action execution happens here — validation
    is decoupled and runs CLI-side (#652 gate-location decision).
    """
    findings = await LaneService().list_governor_inbox(limit=limit)
    return {
        "count": len(findings),
        "findings": [
            {**finding, "close_command": close_command(finding["id"])}
            for finding in findings
        ],
    }


@router.get(
    "/next",
    response_model=LaneFindingWithBundle,
    summary="Pull the next delegated finding (FIFO head)",
    description=(
        "Return the oldest delegated finding — the lane's 'pull next work' "
        "surface — or 404 if the lane is empty. The rich context bundle (#653) "
        "will enrich this later; for now the raw finding is returned. Declared "
        "before /{finding_id} so 'next' is not captured as an id."
    ),
)
# ID: 4480959b-2563-4b04-94bc-35fab10b67e4
async def next_delegated_finding() -> dict:
    """Return the oldest delegated finding, or 404 if the lane is empty."""
    finding = await LaneService().next_delegated_finding()
    if finding is None:
        raise HTTPException(status_code=404, detail="Lane is empty.")
    return finding


@router.get(
    "/{finding_id}",
    response_model=LaneFindingWithBundle,
    summary="Get a single delegated finding with its context bundle",
    description=(
        "Return one delegated finding by id (lane work only, not an alarm "
        "from the list) enriched with the #653 context bundle — rule rationale, "
        "whether the rule is still in the active registry, and the "
        "remediation-map guidance. 404 if it is not a live lane item — already "
        "worked, resolved, or never delegated."
    ),
)
# ID: 22240f3e-72c0-433f-8f93-e29cb3462f82
async def get_delegated_finding(
    finding_id: str = Path(..., description="Blackboard finding id (uuid)."),
) -> dict:
    """Return a single delegated finding + bundle, or 404 if not a live lane item."""
    finding = await LaneService().get_finding_bundle(finding_id)
    if finding is None:
        raise HTTPException(
            status_code=404,
            detail=f"Not a live delegated lane item: {finding_id}",
        )
    return finding


@router.post(
    "/{finding_id}/claim",
    response_model=LaneClaimResponse,
    dependencies=[require_governor],
    summary="Mark a delegated finding as being worked",
    description=(
        "Stamp a delegated finding as in-progress by an external agent (ADR-109 "
        "§2). Claiming does not change the finding's status — it stays a live "
        "lane item — it only records who is working it so it is visibly tracked, "
        "not parked. 404 if it is not a live lane item."
    ),
)
# ID: 501609c9-9d61-454f-b452-a48463e2978c
async def claim_delegated_finding(
    finding_id: str = Path(..., description="Delegated finding id (uuid)."),
    agent: str = Query(..., description="Identity of the working agent."),
) -> dict:
    """Mark a delegated finding as being worked; 404 if not a live lane item."""
    claimed = await LaneService().claim_delegated_finding(finding_id, agent)
    if not claimed:
        raise HTTPException(
            status_code=404,
            detail=f"Not a live delegated lane item: {finding_id}",
        )
    return {"finding_id": finding_id, "claimed_by": agent, "status": "indeterminate"}


@router.post(
    "/{finding_id}/propose",
    status_code=201,
    response_model=LaneProposeResponse,
    dependencies=[require_governor],
    summary="Ingest a validated agent diff as a human-gated proposal",
    description=(
        "Create a human-gated multi-file proposal from an agent-authored diff "
        "that has already cleared `assisted.validate_diff` (ADR-109 D3/D4). "
        "This endpoint is transport-only: LaneService constructs a frozen "
        "`ValidatedRemediationCandidate` via the Body-owned trusted validation "
        "service (ADR-154 D2), which re-reads the persisted verdict of the "
        "named validation run from `core.fix_runs` (it never trusts the "
        "caller's claim that validation passed) and confirms the submitted "
        "patch matches the bytes that were validated. The existing "
        "`proposals approve`/`execute` path drives the rest."
    ),
)
# ID: fb52b378-96eb-41fb-a834-127f992e75a0
async def propose_diff(
    finding_id: str = Path(..., description="Delegated finding id (uuid)."),
    body: ProposeRequest = Body(...),
) -> dict:
    """Ingest a validated diff as a governed, human-gated proposal.

    The validation gate is the auto-firing oracle: the recorded verdict — not
    the caller — decides whether the diff is approvable. The proposal's own
    approval gate (#654) re-checks the recorded result before the governor can
    approve.
    """
    try:
        proposal_id, production_set = await LaneService().propose_validated_diff(
            finding_id=finding_id,
            patch=body.patch,
            validation_run_id=body.validation_run_id,
        )
    except CandidateConstructionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LaneProposeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {
        "proposal_id": proposal_id,
        "status": "pending",
        "approval_required": True,
        "scope_files": production_set,
    }
