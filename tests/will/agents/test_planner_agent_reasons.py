# tests/will/agents/test_planner_agent_reasons.py

"""What the planner records about a plan it made or refused (#905), and what it
says about the search of the law (#1734)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.models import ExecutionTask, TaskParams
from shared.models.execution_models import PlanExecutionError
from will.agents.planner_agent import PlannerAgent
from will.orchestration.goal_run_records import planner_decisions


_AGENT = "will.agents.planner_agent"


async def _plan(outcome: object) -> PlannerAgent:
    """Run one planning attempt whose answer parses to *outcome*."""
    with (
        patch(f"{_AGENT}.PromptModel") as prompts,
        patch(f"{_AGENT}.DecisionTracer", return_value=_tracer()),
        patch(f"{_AGENT}.PathResolver"),
        patch(f"{_AGENT}.build_planning_prompt", return_value="prompt"),
        patch(f"{_AGENT}.parse_and_validate_plan", side_effect=[outcome]),
    ):
        prompts.load.return_value.invoke = AsyncMock(return_value="answer")
        agent = PlannerAgent(
            cognitive_service=MagicMock(aget_client_for_role=AsyncMock()),
            repo_path=Path("/repo"),
            qdrant_service=None,
            max_retries=1,
        )
        agent._load_qa_constraints = MagicMock(return_value="")  # type: ignore[method-assign]
        if isinstance(outcome, Exception):
            with pytest.raises(PlanExecutionError):
                await agent.create_execution_plan("tidy up")
        else:
            await agent.create_execution_plan("tidy up")
    return agent


def _tracer() -> object:
    """The real tracer's record(), without its directory on disk."""
    from will.orchestration.decision_tracer import DecisionTracer

    tracer = DecisionTracer.__new__(DecisionTracer)
    tracer.decisions = []
    return tracer


async def test_a_plan_is_recorded_with_the_purpose_of_each_step() -> None:
    task = ExecutionTask(
        step="Remove the unused helper",
        action="file.edit",
        params=TaskParams(file_path="src/foo.py"),
    )
    (decision,) = planner_decisions(await _plan([task]))
    assert decision["context"]["plan"] == [
        {"action": "file.edit", "purpose": "Remove the unused helper"}
    ]


async def test_a_plan_that_never_became_valid_is_recorded_with_the_reason() -> None:
    error = PlanExecutionError("step 2 names no action")
    (decision,) = planner_decisions(await _plan(error))
    assert "step 2 names no action" in decision["rationale"]
    assert decision["chosen_action"] == "Refused the plan after the last retry"


@pytest.mark.parametrize("qdrant", [None, MagicMock()])
def test_only_a_missing_qdrant_is_reported_as_missing(
    qdrant: MagicMock | None,
) -> None:
    with (
        patch(f"{_AGENT}.PromptModel"),
        patch(f"{_AGENT}.DecisionTracer"),
        patch(f"{_AGENT}.PolicyVectorizer"),
        patch(f"{_AGENT}.logger") as log,
    ):
        agent = PlannerAgent(MagicMock(), Path("/repo"), qdrant_service=qdrant)

    warned = any("Qdrant not available" in str(c) for c in log.warning.mock_calls)
    assert warned is (qdrant is None)
    assert (agent.policy_vectorizer is None) is (qdrant is None)
