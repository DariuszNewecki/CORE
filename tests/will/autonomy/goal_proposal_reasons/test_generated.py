from __future__ import annotations

from will.autonomy.goal_proposal_reasons import goal_run_ref


# ID: 1f1bea9c-3e7a-40a8-916f-0d4206f6342b
def test_goal_run_ref():
    assert goal_run_ref("abc123") == "goal_run.abc123"


from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from will.autonomy.goal_proposal_reasons import planner_reasons


@pytest.mark.asyncio
# ID: 770461b6-9acb-43d0-93ec-9547fb27aa61
async def test_planner_reasons():
    proposal = SimpleNamespace(
        created_by="api.develop_goal",
        provenance=SimpleNamespace(anchor_refs=["goal_run.abcdef123456"]),
    )
    decisions = [{"step": "choose_goal", "decision": "proceed"}]

    blackboard = AsyncMock()
    blackboard.fetch_run_decisions = AsyncMock(return_value=decisions)

    with patch(
        "will.autonomy.goal_proposal_reasons.service_registry.get_blackboard_service",
        new=AsyncMock(return_value=blackboard),
    ):
        result = await planner_reasons(proposal)

    assert result == decisions
    blackboard.fetch_run_decisions.assert_awaited_once_with("abcdef123456")
