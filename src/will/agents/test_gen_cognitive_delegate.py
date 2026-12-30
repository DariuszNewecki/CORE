# src/will/agents/test_gen_cognitive_delegate.py
"""
TestGenCognitiveDelegate — Will-tier CognitiveFlowDelegate for flow.build_test_for_symbol.

Implements shared.protocols.CognitiveFlowDelegate for the "test_generation" cognitive
capability. Handles the "generate.test_snippet" cognitive step by:
  1. Extracting symbol source code via AST (prompt-grounding context), and from
     ContextService what that code uses: its imports and their interfaces (#1698)
  2. Deriving the importable module path
  3. Computing the target test file path
  4. Running PromptModelIterativeAgent with the iterative generate → validate → repair loop
  5. Returning {"generated_code": <accepted code>} for FlowExecutor to thread downstream

ADR-140 D6.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from shared.infrastructure.intent.test_coverage_paths import source_to_test_path
from shared.logger import getLogger
from shared.protocols.cognitive_flow_delegate import CognitiveStepError
from shared.utils.test_gen_utils import (
    derive_module_path,
    extract_action_id,
    extract_constructor_signature,
    extract_referenced_module_constants,
    extract_symbol_code,
)
from will.agents.acceptance.conditions import (
    BreakProofAcceptanceCondition,
    CompositeAcceptanceCondition,
    IntentGuardAcceptanceCondition,
    PytestAcceptanceCondition,
)
from will.agents.prompt_model_iterative_agent import (
    GenerationFailedError,
    PromptModelIterativeAgent,
)


if TYPE_CHECKING:
    from shared.context import CoreContext

logger = getLogger(__name__)

_INITIAL_PROMPT = "context_aware_test_gen"
_REPAIR_PROMPT = "context_aware_test_gen_repair"

# Goes into the prompts' "used_code" input, for a protected action only. Not a
# new input: a prompt that asks for one the running code does not send fails.
_CALL_OF_A_PROTECTED_ACTION = """

How a test calls `{symbol_name}`:
It is a protected action (`@atomic_action`). Called directly it raises
GovernanceBypassError before its own code runs. Make EVERY call of it in the
test inside this authorization, also a call that is expected to fail:

from shared.governance_token import authorize_execution

with authorize_execution({action_id}):
    ...  # call {symbol_name} here

Do not patch the check away and do not go around it with `__wrapped__`."""

_CONTEXT_INPUTS = frozenset(
    {"file_path", "symbol_name", "symbol_code", "module_path", "used_code"}
)
# What this code gives each prompt; will.autonomy.test_generation_model asks,
# before a test is started, whether the prompts want more (#1720).
PROMPT_INPUTS: dict[str, frozenset[str]] = {
    _INITIAL_PROMPT: _CONTEXT_INPUTS,
    _REPAIR_PROMPT: _CONTEXT_INPUTS | {"violations_summary", "previous_code"},
}


# ID: 901c0aa6-64b0-47cf-9105-a88675708717
class TestGenCognitiveDelegate:
    """
    CognitiveFlowDelegate implementation for the test_generation cognitive capability.

    Handles the "generate.test_snippet" step declared in flow.build_test_for_symbol.yaml.
    Injected into FlowExecutor by ProposalExecutor._build_cognitive_delegate() when
    flow_def.cognitive_capability == "test_generation" (ADR-140 D9).
    """

    def __init__(self, core_context: CoreContext) -> None:
        self._core_context = core_context
        self._agent = PromptModelIterativeAgent()

    # ID: d128250b-8dcd-42f6-ab38-e85e11cba628
    async def execute_cognitive_step(
        self,
        step_ref: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Execute a cognitive step for test generation.

        Supported step_refs:
          "generate.test_snippet" — iterative LLM generation of a pytest test snippet.

        Raises CognitiveStepError on unknown step_ref or generation failure.
        """
        if step_ref == "generate.test_snippet":
            return await self._generate_test_snippet(params)

        raise CognitiveStepError(
            step_ref=step_ref,
            reason=f"TestGenCognitiveDelegate does not handle step_ref {step_ref!r}",
        )

    async def _generate_test_snippet(self, params: dict[str, Any]) -> dict[str, Any]:
        """Generate one accepted pytest test snippet for the given symbol."""
        source_file: str = params["source_file"]
        symbol_name: str = params["symbol_name"]
        signature: str = params.get("signature", "")

        repo_root: Path = self._core_context.git_service.repo_path
        source_path = repo_root / source_file

        # Resolve test target path (needed for IntentGuard in the agent).
        try:
            target_path = source_to_test_path(source_file)
        except ValueError as exc:
            raise CognitiveStepError(
                step_ref="generate.test_snippet",
                reason=f"Cannot derive test path: {exc}",
            ) from exc

        # Extract symbol source code for prompt grounding.
        symbol_code = extract_symbol_code(source_path, symbol_name)
        if not symbol_code:
            symbol_code = f"# {signature}"

        # Method-level symbols (dotted ClassName.method_name) never include
        # the containing class's constructor in symbol_code above — the
        # method body alone doesn't say whether the class needs constructor
        # arguments. Prepend it when present so instantiation isn't a guess.
        class_name, _dot, method_name = symbol_name.partition(".")
        if method_name:
            constructor_code = extract_constructor_signature(source_path, class_name)
            if constructor_code:
                symbol_code = (
                    f"# {class_name}.__init__ (constructor context for "
                    f"instantiating the class under test):\n"
                    f"{constructor_code}\n\n"
                    f"# Method under test:\n{symbol_code}"
                )

        # Module-level constants the symbol reads but doesn't define (e.g. a
        # worker's run() reading _ARTIFACT_TYPE = "python") are never in
        # symbol_code either -- confirmed live producing plausible-but-wrong
        # guessed values in generated assertions. Append their real source
        # so the LLM has the actual value, not a guess.
        referenced_constants = extract_referenced_module_constants(
            source_path, symbol_name
        )
        if referenced_constants:
            symbol_code = (
                f"# Module-level constants referenced by the symbol under "
                f"test (their real values, not to be guessed):\n"
                f"{referenced_constants}\n\n"
                f"{symbol_code}"
            )

        used_code = self._used_code(source_path, symbol_name, symbol_code)
        action_id = extract_action_id(source_path, symbol_name)
        if action_id:
            used_code += _CALL_OF_A_PROTECTED_ACTION.format(
                symbol_name=symbol_name, action_id=action_id
            )

        module_path = derive_module_path(source_file)

        # Acquire cognitive service (prefer pre-warmed; fall back to registry).
        cognitive_service = self._core_context.cognitive_service
        if cognitive_service is None:
            try:
                cognitive_service = (
                    await self._core_context.registry.get_cognitive_service()
                )
            except Exception as exc:
                raise CognitiveStepError(
                    step_ref="generate.test_snippet",
                    reason=f"Cognitive service unavailable: {exc}",
                    record={"attempts": 0},
                ) from exc

        context = {
            "file_path": source_file,
            "symbol_name": symbol_name,
            "symbol_code": symbol_code,
            "module_path": module_path,
            "used_code": used_code,
        }

        # Capture the target test file's pre-loop content once (ADR-140 Amendment
        # 2026-07-14, later). PytestAcceptanceCondition recomputes base + candidate
        # and overwrites on every iteration — it must not accumulate onto its own
        # prior (rejected) candidate.
        target_test_path = repo_root / target_path
        base_content = (
            target_test_path.read_text(encoding="utf-8")
            if target_test_path.exists()
            else ""
        )

        from body.atomic.executor import ActionExecutor

        executor = ActionExecutor(self._core_context)
        acceptance = CompositeAcceptanceCondition(
            [
                IntentGuardAcceptanceCondition(
                    repo_root=repo_root, target_path=target_path
                ),
                PytestAcceptanceCondition(
                    executor=executor,
                    source_file=source_file,
                    target_path=target_path,
                    base_content=base_content,
                ),
                BreakProofAcceptanceCondition(
                    executor=executor,
                    source_file=source_file,
                    symbol_name=symbol_name,
                    target_path=target_path,
                    base_content=base_content,
                ),
            ]
        )

        try:
            generated_code = await self._agent.generate(
                prompt_name=_INITIAL_PROMPT,
                repair_prompt_name=_REPAIR_PROMPT,
                context=context,
                target_path=target_path,
                acceptance=acceptance,
                cognitive_service=cognitive_service,
                step_ref="generate.test_snippet",
                task_type="test_generation",
            )
        except GenerationFailedError as exc:
            self._log_outcome("not accepted", source_file, symbol_name, used_code)
            logger.error(
                "TestGenCognitiveDelegate: generation failed for %s::%s — %s "
                "(%d attempt(s), %d violations)",
                source_file,
                symbol_name,
                exc.reason,
                exc.attempts,
                len(exc.violations),
            )
            raise CognitiveStepError(
                step_ref="generate.test_snippet",
                reason=exc.reason,
                details=exc.violations,
                record=self._record(used_code),
            ) from exc

        self._log_outcome("accepted", source_file, symbol_name, used_code)
        # The flow passes on only what it declares; the others stay in the
        # proposal's record, where the effect of used_code can be counted (#1698)
        # and how well each test proved itself (#1706).
        return {
            "generated_code": generated_code,
            **self._record(used_code),
            **self._proof(),
        }

    def _record(self, used_code: str) -> dict[str, Any]:
        """What the proposal keeps of the tries, accepted in the end or not."""
        return {
            "attempts": self._agent.attempts,
            "tries": self._agent.tries,
            "used_code_chars": len(used_code),
        }

    def _proof(self) -> dict[str, Any]:
        """The numbers of the break check on the last try, if it got there."""
        last = self._agent.tries[-1] if self._agent.tries else {}
        keys = ("proof", "breaks_tried", "breaks_noticed", "breaks_not_judged")
        return {key: last[key] for key in keys if key in last}

    def _used_code(self, source_path: Path, symbol_name: str, code: str) -> str:
        """The imports *code* uses and what they offer, as text for the prompt.
        Context that cannot be made is a WARNING, and the prompt says so too."""
        try:
            service = self._core_context.context_service
            imports = service.used_imports(
                source_path.read_text(encoding="utf-8"), code
            )
            interfaces = service.available_code(f"{imports}\n{code}")
        except Exception as exc:
            logger.warning(
                "TestGenCognitiveDelegate: cannot tell what %s::%s uses - %s",
                source_path,
                symbol_name,
                exc,
            )
            return f"(could not be read: {exc})"
        parts = [f"Imports at the top of its file:\n{imports or '(none)'}"]
        if interfaces:
            parts.append(f"What these offer, from CORE's own source:\n{interfaces}")
        return "\n\n".join(parts)

    def _log_outcome(
        self,
        outcome: str,
        source_file: str,
        symbol_name: str,
        used_code: str,
    ) -> None:
        proof = self._proof()
        logger.info(
            "TestGenCognitiveDelegate: %s::%s %s after %d attempt(s), "
            "%d characters on what it uses, proof: %s (%s of %s breaks noticed)",
            source_file,
            symbol_name,
            outcome,
            self._agent.attempts,
            len(used_code),
            proof.get("proof", "not reached"),
            proof.get("breaks_noticed", 0),
            proof.get("breaks_tried", 0),
        )
