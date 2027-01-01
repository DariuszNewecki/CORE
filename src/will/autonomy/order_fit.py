# src/will/autonomy/order_fit.py
"""Whether an order's prompts fit the models it would use (#1762).

Looked at before the first AI call of an order, and by ``llm-resources check``.
What a step needs is a lower bound: the author of the code also gets the context
found for the step. ``LLMClient`` checks each prompt again before it is sent.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shared.ai.prompt_model import PromptModel
from shared.logger import getLogger
from will.agents.planner_agent import PlannerAgent
from will.autonomy.order_tester import PROMPT as _TESTER
from will.autonomy.order_tester import source_block
from will.autonomy.plan_to_proposal import (
    files_named_in_order,
    order_planning_note,
    order_target_files,
)


logger = getLogger(__name__)

_AUTHOR = "code_generation_task_step_prompt"


@dataclass(frozen=True)
# ID: fa600d4e-cd6d-440d-b25b-f02dffbb4aa2
class OrderFit:
    """``fits`` is None when a model's window is not known."""

    fits: bool | None
    detail: str


# ID: c288e8a6-c58f-4161-8981-851d50df96c4
async def order_fit(
    cognitive_service: Any, repo_path: Path, goal: str = ""
) -> OrderFit:
    """Compare what the order *goal* needs with the models' windows; without a
    goal, what every order needs. Calls no model, and never raises."""
    unknown: list[str] = []
    fitting: list[str] = []
    try:
        for step, role, strongest, needed in _steps(cognitive_service, repo_path, goal):
            client = await cognitive_service.aget_client_for_role(
                role, high_reasoning=strongest
            )
            model, window = await client.model_window()
            needs = f"{step} needs at least about {needed} tokens"
            if window is None:
                unknown.append(f"{needs}; the window of {model} is unknown")
            elif needed > window:
                return OrderFit(
                    False,
                    f"{needs}, {model} has {window}. Use a model with a larger "
                    "window: core-admin llm-resources setup --write "
                    "--chat-model <model>",
                )
            else:
                fitting.append(f"{needs}, {model} has {window}")
    except Exception as exc:
        logger.warning("Cannot tell whether an order fits the models", exc_info=True)
        return OrderFit(None, f"could not be checked: {type(exc).__name__}: {exc}")
    return OrderFit(None if unknown else True, "; ".join(unknown or fitting))


def _steps(
    cognitive_service: Any, repo_path: Path, goal: str
) -> list[tuple[str, str, bool, int]]:
    """Each kind of AI step of an order: its name, its role, whether it asks for
    the strongest model, what it needs."""
    planner = PlannerAgent(cognitive_service=cognitive_service, repo_path=repo_path)
    planning = planner.tokens_needed(
        goal, order_planning_note(goal, repo_path), order_target_files(goal, repo_path)
    )
    # The author gets the whole file, and one step writes one file.
    files = {
        path: (repo_path / path).read_text(encoding="utf-8")
        for path in files_named_in_order(goal, repo_path)
    }
    author = PromptModel.load(_AUTHOR)
    writing = max(
        author.tokens_needed({"task_step": goal + text}, [path] if path else [])
        for path, text in (files or {"": ""}).items()
    )
    # The author of the test gets every changed file; here the largest one.
    tester = PromptModel.load(_TESTER)
    testing = max(
        tester.tokens_needed(
            {
                "order": goal,
                "sources": source_block(path, text) if path else "",
                "types": "",
                "second_try": "",
            },
            [path] if path else [],
        )
        for path, text in (files or {"": ""}).items()
    )
    return [
        ("planning", planner.plan_goal_model.manifest.role, False, planning),
        ("writing the test", tester.manifest.role, True, testing),
        ("writing the code", author.manifest.role, False, writing),
    ]
