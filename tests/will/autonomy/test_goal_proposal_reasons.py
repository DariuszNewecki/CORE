# tests/will/autonomy/test_goal_proposal_reasons.py

"""The approver finds the planner's reasons from the proposal (#905)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from will.autonomy.goal_proposal_reasons import (
    GOAL_PROPOSAL_CREATED_BY,
    goal_run_ref,
    planner_reasons,
)
from will.autonomy.proposal import Proposal, ProposalProvenance


RUN_ID = "3f2b8c1e-1d1a-4c55-9a55-0d6c3c1f2a77"


def _proposal(refs: list[str], created_by: str = GOAL_PROPOSAL_CREATED_BY) -> Proposal:
    return Proposal(
        goal="tidy up",
        created_by=created_by,
        provenance=ProposalProvenance(
            anchor_kind="governor_request",
            anchor_refs=refs,
            problem_owner="governor",
            producer="core:goal_execution",
        ),
    )


async def _reasons(proposal: Proposal) -> tuple[list, AsyncMock]:
    fetch = AsyncMock(return_value=[{"index": 1, "rationale": "because"}])
    with patch("will.autonomy.goal_proposal_reasons.service_registry") as registry:
        registry.get_blackboard_service = AsyncMock(
            return_value=MagicMock(fetch_run_decisions=fetch)
        )
        return await planner_reasons(proposal), fetch


async def test_the_run_named_on_the_proposal_is_followed() -> None:
    reasons, fetch = await _reasons(_proposal(["tidy up", goal_run_ref(RUN_ID)]))
    assert reasons == [{"index": 1, "rationale": "because"}]
    fetch.assert_awaited_once_with(RUN_ID)


@pytest.mark.parametrize(
    "proposal",
    [
        _proposal(["tidy up"]),
        _proposal(["tidy up", "goal_run.%"]),
        _proposal([goal_run_ref(RUN_ID)], created_by="api.proposals_submit"),
        Proposal(goal="tidy up", created_by=GOAL_PROPOSAL_CREATED_BY),
    ],
    ids=["no run named", "a wildcard", "a submitted change", "no provenance"],
)
async def test_nothing_else_is_followed(proposal: Proposal) -> None:
    reasons, fetch = await _reasons(proposal)
    assert reasons == []
    fetch.assert_not_awaited()
