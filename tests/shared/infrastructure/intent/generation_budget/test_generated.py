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
