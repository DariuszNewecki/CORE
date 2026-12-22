# tests/will/autonomy/test_proposal_service_reject_routing.py

"""ProposalService.reject routes revival by proposal lineage (ADR-109 D4,
ADR-154 D3).

An assisted-lane proposal carries ``constitutional_constraints['assisted_lane']``
and its deferred finding is ``resolution_mechanism='human'`` — which the generic
``revive_findings_for_failed_proposal`` predicate (``='reaudit'``) would never
match, stranding the finding. A ceremony proposal carries
``constitutional_constraints['proposal_origin'] == 'ceremony'`` and its deferred
finding is ``resolution_mechanism='reaudit'`` — the OPPOSITE mismatch: the
assisted-lane helper's predicate (``='human'``) would never match it either.
reject() therefore uses one operation per mechanism. All lineages land a
rejected proposal's findings at indeterminate+human; the plain autonomous
lineage used to go back to awaiting_reaudit, and so to the same proposal again
(#920).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from will.autonomy.proposal import Proposal
from will.autonomy.proposal_service import ProposalService


def _service_with(proposal: Proposal | None) -> tuple[ProposalService, AsyncMock]:
    svc = ProposalService(session=MagicMock())
    svc._state_manager = AsyncMock()
    svc._repository = AsyncMock()
    svc._repository.get = AsyncMock(return_value=proposal)

    bb = AsyncMock()
    bb.revive_delegated_findings_for_rejected_proposal = AsyncMock(
        return_value={"revived_count": 1}
    )
    bb.revive_ceremony_findings_for_rejected_proposal = AsyncMock(
        return_value={"revived_count": 2}
    )
    bb.revive_findings_for_failed_proposal = AsyncMock(
        return_value={"revived_count": 3}
    )
    return svc, bb


async def test_reject_assisted_lane_routes_to_lane_revival():
    proposal = Proposal(constitutional_constraints={"assisted_lane": True})
    svc, bb = _service_with(proposal)

    with patch(
        "will.autonomy.proposal_service.service_registry.get_blackboard_service",
        AsyncMock(return_value=bb),
    ):
        out = await svc.reject("p-1", "needs a different approach")

    assert out == 1
    svc._state_manager.reject.assert_awaited_once_with(
        "p-1", "needs a different approach"
    )
    bb.revive_delegated_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="p-1", reason="needs a different approach"
    )
    bb.revive_findings_for_failed_proposal.assert_not_called()


async def test_reject_ceremony_routes_to_ceremony_revival_not_assisted_or_generic():
    """ADR-154 D3, the trap the governor specifically flagged: rejecting a
    ceremony proposal must land at indeterminate+human via the DEDICATED
    ceremony revival operation — not the assisted-lane helper (whose
    predicate requires resolution_mechanism='human', which a ceremony
    finding never has) and not the generic awaiting_reaudit path (which
    would silently re-enter the autonomous loop after an explicit human
    rejection)."""
    proposal = Proposal(constitutional_constraints={"proposal_origin": "ceremony"})
    svc, bb = _service_with(proposal)

    with patch(
        "will.autonomy.proposal_service.service_registry.get_blackboard_service",
        AsyncMock(return_value=bb),
    ):
        out = await svc.reject("p-ceremony-1", "candidate not architecturally sound")

    assert out == 2
    bb.revive_ceremony_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="p-ceremony-1", reason="candidate not architecturally sound"
    )
    bb.revive_delegated_findings_for_rejected_proposal.assert_not_called()
    bb.revive_findings_for_failed_proposal.assert_not_called()


async def test_reject_autonomous_goes_to_the_governor_not_back_to_the_loop():
    proposal = Proposal(constitutional_constraints={})  # no assisted_lane marker
    svc, bb = _service_with(proposal)

    with patch(
        "will.autonomy.proposal_service.service_registry.get_blackboard_service",
        AsyncMock(return_value=bb),
    ):
        out = await svc.reject("p-2", "stale")

    assert out == 2
    bb.revive_ceremony_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="p-2", reason="stale"
    )
    bb.revive_findings_for_failed_proposal.assert_not_called()
    bb.revive_delegated_findings_for_rejected_proposal.assert_not_called()


async def test_reject_missing_proposal_goes_to_the_governor():
    """If the proposal row cannot be loaded, the governor still gets the
    finding; assisted-lane lineage is not assumed."""
    svc, bb = _service_with(None)

    with patch(
        "will.autonomy.proposal_service.service_registry.get_blackboard_service",
        AsyncMock(return_value=bb),
    ):
        out = await svc.reject("p-3", "gone")

    assert out == 2
    bb.revive_ceremony_findings_for_rejected_proposal.assert_awaited_once()
    bb.revive_findings_for_failed_proposal.assert_not_called()
    bb.revive_delegated_findings_for_rejected_proposal.assert_not_called()


async def test_reject_finding_wrong_suppresses_and_never_revives():
    """The finding is not a problem: it is suppressed, on the caller's authority."""
    svc, bb = _service_with(Proposal(constitutional_constraints={}))
    bb.suppress_findings_for_rejected_proposal.return_value = ["f-1"]

    with patch(
        "will.autonomy.proposal_service.service_registry.get_blackboard_service",
        AsyncMock(return_value=bb),
    ):
        out = await svc.reject_finding_wrong(
            "p-4",
            "this is how it should be",
            resolved_by="governor",
            resolution_authority="principal.governor",
        )

    assert out == ["f-1"]
    svc._state_manager.reject.assert_awaited_once_with(
        "p-4", "this is how it should be"
    )
    bb.suppress_findings_for_rejected_proposal.assert_awaited_once_with(
        proposal_id="p-4",
        reason="this is how it should be",
        resolved_by="governor",
        resolution_authority="principal.governor",
        resolved_by_original=None,
    )
    bb.revive_ceremony_findings_for_rejected_proposal.assert_not_called()
    bb.revive_findings_for_failed_proposal.assert_not_called()
