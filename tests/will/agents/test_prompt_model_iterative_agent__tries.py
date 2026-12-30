# tests/will/agents/test_prompt_model_iterative_agent__tries.py
"""A try that ended without a verdict is on record too."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from will.agents import prompt_model_iterative_agent as mod
from will.agents.acceptance.conditions import AcceptanceResult


async def _generate(invoke: AsyncMock, evaluate: AsyncMock) -> list[dict]:
    agent = mod.PromptModelIterativeAgent()
    with (
        patch.object(mod.PromptModel, "load", return_value=MagicMock(invoke=invoke)),
        pytest.raises(mod.GenerationFailedError),
    ):
        await agent.generate(
            prompt_name="p",
            repair_prompt_name="r",
            context={},
            target_path="tests/x.py",
            acceptance=MagicMock(evaluate=evaluate),
            cognitive_service=AsyncMock(),
        )
    return agent.tries


async def test_the_ai_call_breaks_down_after_a_refusal() -> None:
    refused = AcceptanceResult(False, "why", ["why"], check="law")
    tries = await _generate(
        AsyncMock(side_effect=["```python\nx = 1\n```", RuntimeError("no route")]),
        AsyncMock(return_value=refused),
    )
    assert tries == [
        {"try": 1, "result": "refused", "check": "law", "reason": "why"},
        {"try": 2, "result": "no result", "check": "AI call", "reason": "no route"},
    ]


async def test_no_answer_in_time() -> None:
    (only,) = await _generate(AsyncMock(side_effect=TimeoutError), AsyncMock())
    assert (only["result"], only["check"]) == ("no result", "AI call")
    assert "no answer within" in only["reason"]


async def test_the_check_breaks_down() -> None:
    (only,) = await _generate(
        AsyncMock(return_value="```python\nx = 1\n```"),
        AsyncMock(side_effect=OSError("disk")),
    )
    assert (only["result"], only["reason"]) == (
        "no result",
        "the check broke down: disk",
    )


async def test_a_prompt_that_does_not_fit_is_no_try() -> None:
    agent = mod.PromptModelIterativeAgent()
    client = AsyncMock()
    with pytest.raises(mod.GenerationFailedError, match="missing required") as caught:
        await agent.generate(
            prompt_name="context_aware_test_gen",
            repair_prompt_name="context_aware_test_gen_repair",
            context={"file_path": "x"},
            target_path="tests/x.py",
            acceptance=AsyncMock(),
            cognitive_service=AsyncMock(
                aget_client_for_role=AsyncMock(return_value=client)
            ),
        )
    assert (caught.value.attempts, agent.attempts, agent.tries) == (0, 0, [])
    client.make_request_with_system_async.assert_not_awaited()
