# src/will/autonomy/proposal_service.py

"""
Proposal Service - High-Level Facade

CONSTITUTIONAL ALIGNMENT:
- Facade Pattern: Simplifies common workflows
- Coordinates Repository + StateManager
- Provides convenience methods for callers

This is the primary entry point for proposal operations.
Use this instead of accessing Repository/StateManager directly.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from body.services.service_registry import service_registry
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from will.autonomy.proposal import Proposal, ProposalStatus
from will.autonomy.proposal_lineage import proposal_lineage
from will.autonomy.proposal_repository import ProposalRepository
from will.autonomy.proposal_state_manager import ProposalStateManager


logger = getLogger(__name__)

_CFG_PR = load_operational_config().proposals


# ID: 3e7146ac-0d64-4caf-b2b9-59b0b4b41228
async def revive_findings_for_rejected_proposal(
    proposal_id: str,
    reason: str,
    constitutional_constraints: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Hand the findings deferred to a rejected proposal to the governor.

    The aftermath of ``ProposalService.reject``: every lineage lands at
    ``indeterminate`` + ``human`` (#920). A rejection is a decision about the
    fix, so the finding must not re-enter the autonomous loop, which would
    propose the same fix again. Two Body operations, because the assisted lane
    parks its findings with ``resolution_mechanism='human'`` and the other
    lineages with ``'reaudit'``; each operation matches only its own.

    The ``ProposalPipelineShopManager`` stuck-deferred-terminal pass keeps its
    own routing on purpose: it acts weeks later with no human present, and
    that turns on absent authority, not on what this function decides.
    """
    bb_service = await service_registry.get_blackboard_service()
    if proposal_lineage(constitutional_constraints) == "assisted_lane":
        return await bb_service.revive_delegated_findings_for_rejected_proposal(
            proposal_id=proposal_id,
            reason=reason,
        )
    return await bb_service.revive_ceremony_findings_for_rejected_proposal(
        proposal_id=proposal_id,
        reason=reason,
    )


# ID: 66c8a04e-bbbe-4a73-9330-80f53e70b409
class ProposalService:
    """
    High-level service for proposal operations.

    Coordinates CRUD (repository) and state management (state manager).

    Usage:
        async with ProposalService.open() as service:
            proposal = await service.get("id")
            await service.mark_completed("id")
    """

    def __init__(self, session: Any):
        self._session = session
        self._repository = ProposalRepository(session)
        self._state_manager = ProposalStateManager(session)

    @classmethod
    @asynccontextmanager
    # ID: 1c11271b-7170-4a70-93d3-25afeb7701c6
    async def open(cls) -> AsyncIterator[ProposalService]:
        """Open service with managed session."""
        async with service_registry.session() as session:
            yield cls(session)

    # -------------------------
    # CRUD Operations (delegate to repository)
    # -------------------------

    # ID: 4b27f951-a174-4623-ba8b-6ca021b74e5e
    async def create(self, proposal: Proposal) -> str:
        """Create new proposal."""
        return await self._repository.create(proposal)

    # ID: 6ffa51f0-c7bd-4ea8-bd18-5cd79c76b6f1
    async def get(self, proposal_id: str) -> Proposal | None:
        """Get proposal by ID."""
        return await self._repository.get(proposal_id)

    # ID: 03c9360e-4bae-4a75-b208-8fe1c0c1d58b
    async def list_by_status(
        self, status: ProposalStatus, limit: int = _CFG_PR.list_limit
    ) -> list[Proposal]:
        """List proposals by status."""
        return await self._repository.list_by_status(status, limit)

    # ID: 94b1d7f3-2e60-4c5a-8b79-e5f02a6d8c13
    async def submitted_changes_failed_since(self, since: datetime) -> list[Proposal]:
        """Submitted changes that were approved and failed after *since*."""
        return await self._repository.submitted_changes_failed_since(since)

    # ID: bcb4b219-9c8e-4309-ab02-8fcdf3d35ecb
    async def list_by_status_paginated(
        self,
        status: ProposalStatus,
        limit: int = _CFG_PR.list_limit,
        after_cursor: str | None = None,
    ) -> tuple[list[Proposal], bool, str | None]:
        """Keyset-paginated list. Returns (proposals, has_more, next_cursor)."""
        return await self._repository.list_by_status_paginated(
            status, limit, after_cursor
        )

    # ID: 49307610-ac29-4e80-bab5-8bc21dd75b6d
    async def list_pending_approval_paginated(
        self,
        limit: int = _CFG_PR.pending_limit,
        after_cursor: str | None = None,
    ) -> tuple[list[Proposal], bool, str | None]:
        """Keyset-paginated pending-approval list. Returns (proposals, has_more, next_cursor).

        Only proposals that passed their pre-approval run are listed
        (will.autonomy.pending_proposal_gate); the others are not yet the
        governor's to look at. A page can hold fewer than ``limit`` items.
        """
        proposals, has_more, cursor = await self._repository.list_by_status_paginated(
            ProposalStatus.PENDING, limit, after_cursor
        )
        ready = [
            p
            for p in proposals
            if (p.validation_results or {}).get("pre_approval_run") is True
        ]
        return ready, has_more, cursor

    # -------------------------
    # State Transitions (delegate to state manager)
    # -------------------------

    # ID: bc89da1a-1a65-4982-8e45-1e85d5bea7c6
    async def mark_completed(self, proposal_id: str) -> None:
        """Mark a finalized proposal as completed (ADR-148 D1).

        No results payload: under the FINALIZING barrier, execution_results is
        persisted at mark_finalizing (executing -> finalizing); mark_completed
        only advances finalizing -> completed and stamps consequence_recorded_at.
        """
        await self._state_manager.mark_completed(proposal_id)

    # ID: c30a8f14-0c38-4c1b-b42b-675d5e498ca7
    async def mark_failed(self, proposal_id: str, reason: str) -> None:
        """Mark proposal as failed."""
        await self._state_manager.mark_failed(proposal_id, reason)

    # ID: b2d228b9-fe0a-436a-9fec-1d4f590e337e
    async def approve(
        self,
        proposal_id: str,
        approved_by: str,
        approval_authority: str,
        approved_by_original: str | None = None,
    ) -> None:
        """Approve proposal.

        approval_authority is non-omittable per URS NFR.5; forwarded to
        ProposalStateManager.approve which validates against the
        proposal_approval_authority closed set.

        Commits the session after the state-manager call, since
        ProposalStateManager.approve no longer commits internally.
        """
        await self._state_manager.approve(
            proposal_id,
            approved_by,
            approval_authority,
            approved_by_original=approved_by_original,
        )
        await self._session.commit()

    # ID: ca316432-a09e-4af3-9a63-82a39b08ebb2
    async def reject(self, proposal_id: str, reason: str) -> int:
        """Reject a proposal because its fix is wrong; the finding is real.

        The findings deferred to it go to the governor inbox and are not
        proposed again (see ``revive_findings_for_rejected_proposal``). When
        the finding itself is wrong, use ``reject_finding_wrong``.

        Returns revived_count (0 if no findings were deferred).
        """
        await self._state_manager.reject(proposal_id, reason)
        proposal = await self._repository.get(proposal_id)
        revival = await revive_findings_for_rejected_proposal(
            proposal_id,
            reason,
            proposal.constitutional_constraints if proposal is not None else None,
        )
        return revival["revived_count"] if revival else 0

    # ID: 1ee7670f-cf48-435e-89dd-578049219aba
    async def reject_finding_wrong(
        self,
        proposal_id: str,
        reason: str,
        *,
        resolved_by: str,
        resolution_authority: str,
        resolved_by_original: str | None = None,
    ) -> list[str]:
        """Reject a proposal because its finding is not a problem (#920).

        The findings deferred to it are suppressed: the sensors never post the
        same rule on the same file again, until the governor re-opens that by
        resolving the suppressed entry. Returns the suppressed finding ids.
        """
        await self._state_manager.reject(proposal_id, reason)
        bb_service = await service_registry.get_blackboard_service()
        return await bb_service.suppress_findings_for_rejected_proposal(
            proposal_id=proposal_id,
            reason=reason,
            resolved_by=resolved_by,
            resolution_authority=resolution_authority,
            resolved_by_original=resolved_by_original,
        )

    # -------------------------
    # Convenience Methods
    # -------------------------
