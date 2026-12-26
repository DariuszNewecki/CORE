from __future__ import annotations

from shared.infrastructure.intent.generation_budget import TaskBudget


# ID: 51008b41-f9df-41d4-9e3f-ca9b223525ba
def test_TaskBudget():
    budget = TaskBudget(max_iterations=10, wall_clock_cap_secs=300)

    assert budget.max_iterations == 10
    assert budget.wall_clock_cap_secs == 300
    assert budget.daily_spend_usd_max is None

    budget_with_cap = TaskBudget(
        max_iterations=5,
        wall_clock_cap_secs=60,
        daily_spend_usd_max=12.5,
    )
    assert budget_with_cap.daily_spend_usd_max == 12.5


from shared.infrastructure.intent.generation_budget import GenerationBudget


# ID: acb8ef00-e405-4ce4-9365-729f9f8a6d5b
def test_GenerationBudget():
    defaults = {
        "default": TaskBudget(5, 1200),
        "code_gen": TaskBudget(8, 900),
    }
    budget = GenerationBudget(defaults)

    result = budget.for_task_type("code_gen")
    assert result.max_iterations == 8
    assert result.wall_clock_cap_secs == 900

    fallback = budget.for_task_type("unknown_type")
    assert fallback.max_iterations == 5
    assert fallback.wall_clock_cap_secs == 1200


from unittest.mock import MagicMock


# ID: 80d8c0e3-521e-4f25-bdb7-593dfab55dcd
def test_GenerationBudget_for_task_type():
    budget = MagicMock(spec=GenerationBudget)
    specific = TaskBudget(5, 120)
    default = TaskBudget(2, 60)
    budget._budgets = {"code": specific, "default": default}

    result = GenerationBudget.for_task_type(budget, "code")

    assert result == specific
    assert result == budget._budgets["code"]


from unittest.mock import patch

from shared.infrastructure.intent.generation_budget import load_generation_budget


# ID: bed6d090-5171-43b8-8710-43d491805c58
def test_load_generation_budget():
    yaml_content = (
        "budgets:\n"
        "  planning:\n"
        "    max_tokens: 1000\n"
        "    max_calls: 10\n"
        "  execution:\n"
        "    max_tokens: 2000\n"
        "    max_calls: 20\n"
    )

    mock_repo = MagicMock()
    mock_repo.load_text.return_value = yaml_content

    with patch(
        "shared.infrastructure.intent.generation_budget.get_intent_repository",
        return_value=mock_repo,
    ):
        budget = load_generation_budget()

    mock_repo.load_text.assert_called_once_with(
        "enforcement/config/generation_budget.yaml"
    )
    assert budget is not None
