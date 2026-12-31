# src/will/agents/coder_agent.py

"""
CoderAgent - Reflexive code generation specialist.

UPGRADED V2.4: Added Semantic Drift Detection.
CONSTITUTIONAL COMPLIANCE V2.5: Integrated RefusalResult handling.
HEALED V2.6: Wired via Shared Protocols to eliminate circular dependencies.
HEALED V2.7: Uses get_intent_guard() singleton (no more redundant instantiation).
HEALED V2.8: _repair_code uses PromptModel.invoke() — ai.prompt.model_required compliant.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from body.governance.intent_guard import get_intent_guard
from shared.ai.prompt_model import PromptModel
from shared.infrastructure.intent.law_roots import intent_root_for
from shared.logger import getLogger
from shared.models import ExecutionTask
from shared.path_resolver import PathResolver
from shared.protocols.cognitive import CognitiveProtocol
from shared.protocols.executor import ActionExecutorProtocol
from will.agents.code_generation import (
    CodeGenerator,
    PatternValidator,
)
from will.agents.coder_agent_refusal_handler import handle_code_generation_result
from will.orchestration.decision_tracer import DecisionTracer


if TYPE_CHECKING:
    from mind.governance.audit_context import AuditorContext
    from shared.infrastructure.context.limb_workspace import LimbWorkspace
    from shared.infrastructure.context.service import ContextService

logger = getLogger(__name__)


# ID: 5b10aac1-26f0-4dcc-babb-e0845e17955e
class CoderAgent:
    """
    The "Reflexive Neuron" of the Octopus limb.

    Now utilizes CognitiveProtocol and ActionExecutorProtocol to ensure
    Mind-Body-Will separation while maintaining v2.5 refusal handling.
    """

    def __init__(
        self,
        cognitive_service: CognitiveProtocol,
        executor: ActionExecutorProtocol,
        prompt_pipeline: Any,
        auditor_context: AuditorContext,
        repo_root: Path,
        context_service: ContextService | None = None,
        workspace: LimbWorkspace | None = None,
    ) -> None:
        self.cognitive_service = cognitive_service
        self.executor = executor
        self.prompt_pipeline = prompt_pipeline
        self.auditor_context = auditor_context
        self.context_service = context_service
        self.workspace = workspace

        self.repo_root = Path(repo_root).resolve()
        path_resolver = PathResolver.from_repo(
            repo_root=self.repo_root, intent_root=intent_root_for(self.repo_root)
        )

        self.tracer = DecisionTracer(
            path_resolver=path_resolver, agent_name="ReflexiveCoder"
        )

        intent_guard = get_intent_guard(
            repo_path=self.repo_root,
            path_resolver=path_resolver,
        )
        self.pattern_validator = PatternValidator(intent_guard)

        self.code_generator = CodeGenerator(
            cognitive_service=self.cognitive_service,
            path_resolver=path_resolver,
            prompt_pipeline=prompt_pipeline,
            tracer=self.tracer,
            context_service=context_service,
        )

    # ID: 6a1fa37d-fa07-40be-bdcc-2741cd608c9c
    async def generate_or_repair(
        self,
        task: ExecutionTask,
        goal: str,
        pain_signal: str | None = None,
        previous_code: str | None = None,
        module_source_context: str | None = None,
    ) -> str:
        """Reflex entry point with v2.5 error handling."""
        try:
            if pain_signal:
                return await self._repair_code(
                    task, goal, pain_signal, previous_code, module_source_context
                )

            return await self._generate_initial(task, goal)
        finally:
            await self.tracer.save_trace()

    async def _generate_initial(self, task: ExecutionTask, goal: str) -> str:
        """A2 pipeline + v2.5 Refusal Handling."""
        logger.info("Reflex: Generating initial logic for '%s'", task.step)

        pattern_id = self.pattern_validator.infer_pattern_id(task)
        requirements = self.pattern_validator.get_pattern_requirements(pattern_id)
        path, workspace = task.params.file_path, self.workspace
        current = ""
        if workspace is not None and path and workspace.exists(path):
            current = workspace.read_text(path)
        usable = self._usable_code(task, goal, current)
        context_str = f"Mission Goal: {goal}{usable}{self._drafting_context(task)}"

        code_or_refusal = await self.code_generator.generate_code(
            task, goal, context_str, pattern_id, requirements
        )

        code = await handle_code_generation_result(
            code_or_refusal,
            session_id=(
                self.tracer.session_id if hasattr(self.tracer, "session_id") else None
            ),
            user_id=None,
        )

        return code

    def _usable_code(self, task: ExecutionTask, goal: str, source: str) -> str:
        """The real definitions of the CORE types the order names and *source*
        imports, so that the author need not guess what they offer. Context that
        cannot be made is a WARNING, and the prompt says so too."""
        path = task.params.file_path
        if self.context_service is None or not path or not path.endswith(".py"):
            return ""
        text = f"{goal}\n{task.step}"
        try:
            try:
                shown = self.context_service.available_code(source, text)
            except SyntaxError:  # a draft sent back because it is not Python
                shown = self.context_service.available_code("", text)
        except Exception as exc:
            logger.warning("Cannot tell what %s can use - %s", path, exc)
            shown = f"(could not be read: {exc})"
        if not shown:
            return ""
        return (
            "\n\n## CORE types and functions for this step, from CORE's own source\n"
            "Use the names shown here; do not guess others. Where this same change "
            f"already rewrote a file, the rewritten text counts.\n{shown}"
        )

    def _drafting_context(self, task: ExecutionTask) -> str:
        """The file as it is now, and what this change has drafted so far.

        The answer replaces the whole file, so the author must see all of it;
        the context package holds only the parts it finds relevant (#1728).
        """
        path = task.params.file_path
        if self.workspace is None or not path:
            return ""
        parts: list[str] = []
        if task.action in ("file.edit", "file.create") and self.workspace.exists(path):
            parts.append(
                f"## Current content of `{path}`\n"
                f"```python\n{self.workspace.read_text(path)}\n```\n"
                "Your answer replaces this file. Return the complete file: every "
                "line above, `# ID:` comments included, changed only where the "
                "step asks for it."
            )
        parts += [
            f"## `{other}`, already rewritten in this same change\n"
            f"```python\n{content}\n```"
            for other, content in self.workspace.get_crate_content().items()
            if other != path
        ]
        return "".join(f"\n\n{part}" for part in parts)

    # ID: b5c1fb36-8266-4888-9840-9297ab7ffca3
    async def _repair_code(
        self,
        task: ExecutionTask,
        goal: str,
        pain_signal: str,
        previous_code: str | None,
        module_source_context: str | None = None,
    ) -> str:
        """Reflexive repair with v2.4 drift detection and v2.5 refusal logging."""
        logger.warning("Reflex: Sensory pain detected. Initiating repair.")

        model = PromptModel.load("coder_repair")

        client = await self.cognitive_service.aget_client_for_role(model.manifest.role)
        src_block = (
            (
                f"\nTARGET MODULE SOURCE\n"
                f"The following is the actual public API of the module(s) named in the error.\n"
                f"Use ONLY the names shown here — do not invent identifiers.\n"
                f"{module_source_context}\n"
            )
            if module_source_context
            else ""
        ) + self._usable_code(task, goal, previous_code or "")
        response = await model.invoke(
            context={
                "goal": goal,
                "task_step": task.step,
                "pain_signal": pain_signal,
                "previous_code": previous_code or "# Missing previous code",
                "module_source_context_block": src_block,
            },
            client=client,
            user_id="reflex_repair",
            target_files=[task.params.file_path] if task.params.file_path else None,
        )

        from shared.utils.parsing import extract_python_code_from_response

        fixed_code = extract_python_code_from_response(response)

        # PRESERVED: v2.5 Refusal Case Recording
        if not fixed_code:
            logger.error("Failed to extract code from repair response")
            from body.infrastructure.repositories.refusal_repository import (
                RefusalRepository,
            )
            from shared.component_primitive import ComponentPhase

            repo = RefusalRepository()
            await repo.record_refusal(
                component_id="reflexive_coder",
                phase=ComponentPhase.EXECUTION.value,
                refusal_type="extraction",
                reason="Cannot extract valid Python code from repair response.",
                suggested_action="Review error message and retry repair.",
                original_request=f"Repair: {task.step}",
                confidence=0.0,
                context_data={"pain_signal": pain_signal[:200]},
                session_id=(
                    self.tracer.session_id
                    if hasattr(self.tracer, "session_id")
                    else None
                ),
            )
            raise ValueError("Failed to extract code from repair response.")

        # PRESERVED: v2.4 Semantic Drift Detection
        alignment_score = await self._calculate_alignment(fixed_code, goal)
        if alignment_score < 0.4:
            logger.error(
                "Semantic Drift Detected! Alignment Score: %.2f", alignment_score
            )

        self.tracer.record(
            agent="ReflexiveCoder",
            decision_type="reflexive_repair",
            rationale=f"Repaired based on pain. Alignment: {alignment_score:.2f}",
            chosen_action="LLM-based logic correction",
            context={"pain": pain_signal[:200], "semantic_alignment": alignment_score},
            confidence=alignment_score,
        )

        return fixed_code

    async def _calculate_alignment(self, code: str, goal: str) -> float:
        """Measures semantic similarity."""
        try:
            v_code = await self.cognitive_service.get_embedding_for_code(code[:2000])
            v_goal = await self.cognitive_service.get_embedding_for_code(goal)
            if not v_code or not v_goal:
                return 0.5
            return sum(a * b for a, b in zip(v_code, v_goal))
        except Exception:
            return 0.5
