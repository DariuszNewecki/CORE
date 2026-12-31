# src/will/agents/planner_agent.py

"""
The PlannerAgent is responsible for decomposing a high-level user goal
into a concrete, step-by-step execution plan.

The planner is sent the rules for the files the goal names, the same way as the
author of the code: PromptModel adds the ConstitutionalEnvelope (#1734).

HARDENING (V2.3.0):
- Removed non-deterministic random cleanup to satisfy P1.2.
- Cleaned imports to reduce layer leakage.
- Memory cleanup is now an explicit CLI command only (core-admin cleanup memory).
"""

from __future__ import annotations

import json
from pathlib import Path

from body.atomic.registry import action_registry
from shared.ai.constitutional_envelope import ConstitutionalEnvelope
from shared.ai.prompt_model import PromptModel
from shared.logger import getLogger
from shared.models import ExecutionTask, PlanExecutionError
from shared.path_resolver import PathResolver
from will.agents.base_planner import build_planning_prompt, parse_and_validate_plan
from will.orchestration.cognitive_service import CognitiveService
from will.orchestration.decision_tracer import DecisionTracer


logger = getLogger(__name__)


# ID: c0bf833c-f3a2-4508-8cd0-1d6474eebb4d
class PlannerAgent:
    """Decomposes goals into constitutionally-aligned executable plans."""

    def __init__(
        self,
        cognitive_service: CognitiveService,
        repo_path: Path,
        max_retries: int = 3,
    ):
        self.cognitive_service = cognitive_service
        self.repo_path = repo_path
        self.max_retries = max_retries
        self.tracer = DecisionTracer()

        # Load PromptModel artifact once
        self.plan_goal_model = PromptModel.load("plan_goal")

    # ID: 52208224-fea7-4d79-baee-d3b07d634624
    async def create_execution_plan(
        self,
        goal: str,
        reconnaissance_report: str = "",
        target_files: list[str] | None = None,
    ) -> list[ExecutionTask]:
        """
        Creates an execution plan from a user goal and a reconnaissance report.

        CONSTITUTIONAL COMPLIANCE:
        - P1.2: Pure planning ? no side effects, no random, no cleanup calls.
        - The rules for target_files travel with the prompt.
        - Tracing: Records decision for every plan created (planning.trace_mandatory).

        Args:
            goal: High-level user goal
            reconnaissance_report: Optional context from ReconnaissanceAgent
            target_files: The files the goal names. Empty when it names none: the
                rules that always apply are sent. None for a target that CORE's
                rules are not for: no rules are sent.

        Returns:
            List of ExecutionTask objects representing the plan
        """
        rules = 0 if target_files is None else self._count_rules(goal, target_files)

        prompt_context = self._prompt_context(goal, reconnaissance_report)

        client = await self.cognitive_service.aget_client_for_role(
            self.plan_goal_model._artifact.manifest.role
        )

        for attempt in range(self.max_retries):
            logger.info(
                "? Planning execution steps (Attempt %d/%d)...",
                attempt + 1,
                self.max_retries,
            )

            response_text = await self.plan_goal_model.invoke(
                context=prompt_context,
                client=client,
                user_id="planner_agent",
                target_files=target_files,
            )
            if response_text:
                try:
                    plan = parse_and_validate_plan(response_text)

                    # MANDATORY TRACING: Record the final plan decision (planning.trace_mandatory)
                    self.tracer.record(
                        agent=self.__class__.__name__,
                        decision_type="task_execution",
                        rationale=(
                            "Decomposed goal into actionable steps "
                            "based on Constitution and QA standards"
                        ),
                        chosen_action=f"Generated plan with {len(plan)} steps",
                        context={
                            "goal": goal,
                            "steps": len(plan),
                            "rules": rules,
                            # The planner's own words for each step (#905).
                            "plan": [
                                {"action": task.action, "purpose": task.step}
                                for task in plan
                            ],
                        },
                        confidence=0.9,
                    )
                    return plan

                except PlanExecutionError as e:
                    logger.warning(
                        "Plan validation failed on attempt %d: %s", attempt + 1, e
                    )
                    if attempt == self.max_retries - 1:
                        self.tracer.record(
                            agent=self.__class__.__name__,
                            decision_type="task_execution",
                            rationale=f"The last plan was not valid: {e}",
                            chosen_action="Refused the plan after the last retry",
                            context={
                                "goal": goal,
                                "steps": 0,
                                "attempts": self.max_retries,
                            },
                            confidence=0.0,
                        )
                        raise

        self.tracer.record(
            agent=self.__class__.__name__,
            decision_type="task_execution",
            rationale=(
                "Exhausted retries without producing a response; returning empty plan"
            ),
            chosen_action="Returned empty plan after exhausted retries",
            context={"goal": goal, "steps": 0, "attempts": self.max_retries},
            confidence=0.0,
        )
        return []

    # ID: d4b59ab6-5084-41c7-b8be-a08b6a2ea17e
    def tokens_needed(
        self,
        goal: str,
        reconnaissance_report: str = "",
        target_files: list[str] | None = None,
    ) -> int:
        """About how many tokens planning this needs, the answer included."""
        return self.plan_goal_model.tokens_needed(
            self._prompt_context(goal, reconnaissance_report), target_files
        )

    def _prompt_context(self, goal: str, reconnaissance_report: str) -> dict[str, str]:
        """What the plan_goal prompt is filled with."""
        # Load QA constraints from policy files
        qa_constraints = self._load_qa_constraints()

        # Enrich the reconnaissance report with QA requirements
        enriched_recon = f"{reconnaissance_report}\n{qa_constraints}"

        # Build action descriptions from the live Registry
        actions = action_registry.list_all()
        action_descriptions = json.dumps(
            [
                {
                    "action_id": a.action_id,
                    "description": a.description,
                    "impact": a.impact_level,
                }
                for a in actions
            ],
            indent=2,
        )

        # Load the planning prompt template
        path_resolver = PathResolver(self.repo_path)
        try:
            prompt_dir = path_resolver.prompt("planner_agent")
            prompt_template = (prompt_dir / "system.txt").read_text(encoding="utf-8")
        except FileNotFoundError:
            logger.error(
                "Constitutional prompt 'planner_agent/system.txt' missing from src/shared/_prompts/"
            )
            raise

        prompt = build_planning_prompt(
            path_resolver=PathResolver(self.repo_path),
            goal=goal,
            action_descriptions_str=action_descriptions,
            reconnaissance_report=enriched_recon,
            prompt_template=prompt_template,
        )
        return {
            "prompt": prompt,
            "goal": goal,
            "action_descriptions_str": action_descriptions,
            "reconnaissance_report": enriched_recon,
        }

    def _count_rules(self, goal: str, target_files: list[str]) -> int:
        """How many rules the prompt will carry. When there are none, the reason
        goes on the record: a plan is never made without them in silence."""
        envelope = ConstitutionalEnvelope.build(target_files)
        if envelope.failure:
            logger.warning("Planning without the rules: %s", envelope.failure)
            self.tracer.record(
                agent=self.__class__.__name__,
                decision_type="task_execution",
                rationale=envelope.failure,
                chosen_action="Planned without the rules",
                context={"goal": goal, "rules": 0},
                confidence=0.0,
            )
        return envelope.rule_count

    # ID: fea75695-6623-4696-b164-3f446f5abe11
    def _load_qa_constraints(self) -> str:
        """
        Loads QA constraints from constitutional policy files.

        Uses PathResolver (injected via repo_path) instead of importing
        settings directly, to comply with architecture.boundary.settings_access.
        """
        import json

        import yaml

        path_resolver = PathResolver(self.repo_path)

        for policy_name in ["purity", "quality_assurance"]:
            try:
                qa_path = path_resolver.policy(policy_name)
                if qa_path.exists():
                    content = qa_path.read_text(encoding="utf-8")
                    data = (
                        json.loads(content)
                        if qa_path.suffix == ".json"
                        else yaml.safe_load(content)
                    )
                    rules = data.get("rules", [])
                    return (
                        f"\n### Quality Assurance Targets\n"
                        f"{json.dumps(rules, indent=2)}"
                    )
            except Exception:
                continue

        return "\n### Quality Assurance Targets\n- Ensure 75%+ test coverage."
