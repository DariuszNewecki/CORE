# src/will/agents/base_planner.py
"""
Base planning utilities - Strategic Action Filter.

CONSTITUTIONAL ENHANCEMENT (V2.3):
- Enforces planning.mutation_only: plans must not contain Read/Analyze steps.
- Validates that ExecutionTask.params.code is None.
- Enforces valid file_path formats.
- Ensures separation between PLANNING and CODE_GENERATION phases.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from shared.logger import getLogger
from shared.models import ExecutionTask, PlanExecutionError
from shared.path_resolver import PathResolver
from shared.utils.parsing import extract_json_from_response
from will.orchestration.prompt_pipeline import PromptPipeline


logger = getLogger(__name__)


# ID: c2df9e04-5177-44a0-bbcc-abbe0e1f7dde
def build_planning_prompt(
    path_resolver: PathResolver,
    goal: str,
    action_descriptions_str: str,
    reconnaissance_report: str,
    prompt_template: str,
) -> str:
    """
    Builds the final planning prompt with explicit Mutation-Only instructions.
    """
    if not isinstance(path_resolver, PathResolver):
        raise TypeError("path_resolver must be a PathResolver instance")

    prompt_pipeline = PromptPipeline(path_resolver.repo_root)

    # Pillar III: Explicitly instruct the Planner to be action-oriented.
    directive = """
STRATEGIC DIRECTIVE: MUTATION-ONLY PLANNING

Your execution plan MUST only contain MUTATING ACTIONS
(Create, Edit, Delete, Sync).

DO NOT include 'Read', 'Analyze', 'Inspect', or 'Understand' steps.
The CoderAgent has its own sensation layer and will read files automatically.

Keep the plan lean. Focus exclusively on the final state of the code.
"""

    base_prompt = prompt_template.format(
        goal=goal,
        action_descriptions=action_descriptions_str,
        reconnaissance_report=reconnaissance_report,
    )

    final_prompt = base_prompt + directive
    return prompt_pipeline.process(final_prompt)


PLAN_KEY = "plan"


# ID: d09b1a07-6800-4c11-88e2-3da4eaefd6bc
def plan_steps(parsed: object) -> list[Any] | None:
    """Return the plan's step list from the LLM's parsed JSON, or ``None``.

    The ``plan_goal`` artifact asks for ``{"plan": [...]}`` -- an OBJECT,
    because provider JSON-object mode (``output.format: json``) constrains
    the root to an object on providers that honour it strictly (Ollama
    coerces a top-level array into a single object; found by the #894
    seeded live run against the pinned ``qwen2.5-coder:3b``), and a
    ``json_schema`` contract is unavailable on DeepSeek (#425). A bare list
    is still accepted: it is what looser providers returned under the
    previous ``[...]`` contract and remains a valid plan.
    """
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        inner = parsed.get(PLAN_KEY)
        if isinstance(inner, list):
            return inner
    return None


# ID: 53af1563-669b-4cd0-b636-671bdd46570d
def parse_and_validate_plan(response_text: str) -> list[ExecutionTask]:
    """
    Parses and validates the execution plan against the Mutation-Only Law.
    """
    try:
        parsed_json = extract_json_from_response(response_text)
        steps = plan_steps(parsed_json)
        if steps is None:
            raise ValueError(
                'LLM did not return a plan: expected {"plan": [...]} or a JSON list.'
            )

        validated_plan: list[ExecutionTask] = []

        # Forbidden actions in an Execution Plan (belong to Reconnaissance)
        forbidden_actions = {"file.read", "inspect", "analyze", "check.audit"}

        for i, task_dict in enumerate(steps, 1):
            if not isinstance(task_dict, dict):
                continue

            action = str(task_dict.get("action", "")).lower()
            step_desc = str(task_dict.get("step", "")).lower()

            # Constitutional check: mutation only
            # "Read x" is no change; "take x, which nothing read before" is one.
            if action in forbidden_actions or step_desc.startswith("read "):
                logger.warning(
                    "Planner attempted to include Read/Analyze step (filtered)."
                )
                continue

            # Constitutional check: no code generation during planning
            params = task_dict.get("params") or {}
            if isinstance(params, dict) and "code" in params:
                if params.get("code"):
                    raise PlanExecutionError(
                        f"Step {i} violates planning.no_code_generation. "
                        "Code belongs in the Code Generation phase."
                    )

            # Constitutional check: valid file_path format
            if isinstance(params, dict) and "file_path" in params:
                file_path = params.get("file_path")
                if file_path and ("/ " in file_path or chr(92) in file_path):
                    raise PlanExecutionError(
                        f"Step {i} has invalid file_path format: {file_path}"
                    )

            # Validate via Pydantic model
            try:
                validated_plan.append(ExecutionTask(**task_dict))
            except ValidationError as e:
                logger.debug("Step %d failed Pydantic validation: %s", i, e)
                continue

        if not validated_plan:
            raise PlanExecutionError(
                "Planner failed to produce any valid mutation steps."
            )

        logger.info(
            "PlannerAgent formed action-oriented plan with %d mutations.",
            len(validated_plan),
        )
        return validated_plan

    except Exception as e:
        if isinstance(e, PlanExecutionError):
            raise
        logger.warning("Plan parsing failed: %s", e)
        raise PlanExecutionError("Failed to create a valid mutation-only plan.") from e
