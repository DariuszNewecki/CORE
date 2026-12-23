# src/will/autonomy/goal_proposal_reasons.py

"""The planner's reasons behind a proposal made from a goal (#905).

GoalExecutionWorker posts them on the blackboard under the run that planned the
goal (``goal_run.<run_id>.decision.<n>``) and names that run on the proposal.
This module writes that name and follows it back, so that the person who
approves reads the reasons with the proposal.
"""

from __future__ import annotations

import re
from typing import Any

from body.services.service_registry import service_registry
from will.autonomy.proposal import Proposal


# Set by CORE only: a submitted change is stamped "api.proposals_submit", so it
# cannot point at another run's reasons.
GOAL_PROPOSAL_CREATED_BY = "api.develop_goal"

_RUN_REF = re.compile(r"goal_run\.([0-9a-fA-F-]{8,64})")


# ID: 7226419e-d983-4860-9bba-51e868368caa
def goal_run_ref(run_id: str) -> str:
    """How a proposal names the goal run that planned it."""
    return f"goal_run.{run_id}"


# ID: 6d9c96b8-034c-4bc4-822b-8134be3e5388
async def planner_reasons(proposal: Proposal) -> list[dict[str, Any]]:
    """The recorded decisions of the run that planned *proposal*, in order.

    Empty for a proposal that was not made from a goal, and for one made
    before the run was named on it.
    """
    if proposal.created_by != GOAL_PROPOSAL_CREATED_BY or proposal.provenance is None:
        return []
    for ref in proposal.provenance.anchor_refs:
        if match := _RUN_REF.fullmatch(ref):
            blackboard = await service_registry.get_blackboard_service()
            return await blackboard.fetch_run_decisions(match[1])
    return []
