from __future__ import annotations

from will.agents.prompt_model_iterative_agent import GenerationFailedError


# ID: 519bf7fe-f3e9-41c4-9641-66859ab63cfd
def test_GenerationFailedError():
    step_ref = "step-42"
    attempts = 3
    violations = ["missing docstring", "line too long"]
    reason = "budget_exhausted"

    error = GenerationFailedError(step_ref, attempts, violations, reason)

    assert error.step_ref == step_ref
    assert error.attempts == attempts
    assert error.violations == violations
    assert error.reason == reason
    assert isinstance(error, Exception)
    assert str(error) == (
        f"Generation failed for {step_ref!r} after {attempts} attempt(s): {reason}"
    )


from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from will.agents.prompt_model_iterative_agent import PromptModelIterativeAgent


@pytest.mark.asyncio
# ID: 2c399879-daf6-4eb4-9113-5a9396abb3bf
async def test_PromptModelIterativeAgent():
    agent = PromptModelIterativeAgent()

    code_body = "def foo():\n    return 1"
    fence = "`" * 3
    raw_response = fence + "python\n" + code_body + "\n" + fence

    mock_model = MagicMock()
    mock_model.manifest = MagicMock()
    mock_model.manifest.role = "codegen"
    mock_model.invoke = AsyncMock(return_value=raw_response)

    mock_cognitive = MagicMock()
    mock_cognitive.aget_client_for_role = AsyncMock(return_value=MagicMock())

    acceptance_result = MagicMock()
    acceptance_result.accepted = True
    acceptance_result.violation_summary = ""
    acceptance_result.violations = []

    mock_acceptance = MagicMock()
    mock_acceptance.evaluate = AsyncMock(return_value=acceptance_result)

    context = {"symbol_code": "def foo(): ..."}

    with (
        patch(
            "will.agents.prompt_model_iterative_agent.PromptModel.load",
            return_value=mock_model,
        ),
        patch(
            "will.agents.prompt_model_iterative_agent.load_generation_budget",
        ) as mock_budget_loader,
    ):
        budget = MagicMock()
        budget.max_iterations = 3
        budget.wall_clock_cap_secs = 60
        budget_loader_instance = MagicMock()
        budget_loader_instance.for_task_type = MagicMock(return_value=budget)
        mock_budget_loader.return_value = budget_loader_instance

        result = await agent.generate(
            prompt_name="context_aware_test_gen",
            repair_prompt_name="context_aware_test_gen_repair",
            context=context,
            target_path="tests/test_foo.py",
            acceptance=mock_acceptance,
            cognitive_service=mock_cognitive,
            step_ref="generate",
            task_type="test_generation",
        )

    assert "def foo()" in result
    assert "return 1" in result
    mock_acceptance.evaluate.assert_awaited_once()


from types import SimpleNamespace

import pytest


_MODULE = "will.agents.prompt_model_iterative_agent"


def _verdict(accepted: bool, summary: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        accepted=accepted,
        violation_summary=summary,
        violations=[summary] if summary else [],
    )


async def _generate(replies: list[str], verdicts: list[SimpleNamespace]):
    model = MagicMock()
    model.invoke = AsyncMock(side_effect=replies)
    budget = SimpleNamespace(max_iterations=2, wall_clock_cap_secs=5)
    acceptance = MagicMock(evaluate=AsyncMock(side_effect=verdicts))
    with (
        patch(f"{_MODULE}.PromptModel.load", return_value=model),
        patch(f"{_MODULE}.load_generation_budget") as load_budget,
    ):
        load_budget.return_value.for_task_type.return_value = budget
        code = await PromptModelIterativeAgent().generate(
            prompt_name="first",
            repair_prompt_name="repair",
            context={"symbol": "foo"},
            target_path="tests/test_foo.py",
            acceptance=acceptance,
            cognitive_service=MagicMock(aget_client_for_role=AsyncMock()),
        )
    return code, model


async def test_PromptModelIterativeAgent_generate() -> None:
    code, model = await _generate(
        ["```python\nbad = 1\n```", "```python\ngood = 1\n```"],
        [_verdict(False, "bad name"), _verdict(True)],
    )

    assert code.strip() == "good = 1"
    repair = model.invoke.await_args_list[1].kwargs["context"]
    assert repair["symbol"] == "foo"
    assert repair["violations_summary"] == "bad name"
    assert "bad = 1" in repair["previous_code"]


async def test_generate_fails_when_the_budget_is_used_up() -> None:
    with pytest.raises(GenerationFailedError) as failed:
        await _generate(
            ["```python\nbad = 1\n```"] * 2,
            [_verdict(False, "bad name")] * 2,
        )

    assert failed.value.reason == "acceptance_rejected"
    assert failed.value.attempts == 2
    assert failed.value.violations == ["bad name"]
