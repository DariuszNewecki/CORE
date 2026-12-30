# src/will/agents/prompt_model_iterative_agent.py
"""
PromptModelIterativeAgent — Will-tier iterative generation for PromptModel.invoke() paths.

Parallel to IterativeCoderAgent (which wraps CoderAgent for ExecutionTask-based flows).
Use this agent when the generation path uses PromptModel.invoke() with custom context
variables rather than CoderAgent's ContextService pipeline.

This agent carries the iterative loop extracted from body/atomic/build_test_for_symbol_action.py
(ADR-140 D5). The behavioral contract is preserved: same budget source, same prompts,
same failure semantics where practical.

ADR-140 Amendment 2026-07-14 (later): the loop's acceptance gate is an injected
AcceptanceCondition rather than a hardcoded IntentGuard check, restoring ADR-135 D6's
pytest-in-the-loop wiring — a rejected candidate's violation_summary (which may now
originate from a runtime pytest failure, not just static analysis) becomes the repair
prompt's feedback signal, identically to how IntentGuard violations were threaded before.

Layer: Will. No filesystem writes. No direct database access. Delegates all mutations
to Body actions via the Flow mechanism.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

from shared.ai.prompt_model import OutputContractError, PromptInputError, PromptModel
from shared.infrastructure.intent.generation_budget import load_generation_budget
from shared.logger import getLogger
from shared.utils.test_gen_utils import extract_from_fences


if TYPE_CHECKING:
    from collections.abc import Callable

    from shared.protocols.cognitive import CognitiveProtocol
    from will.agents.acceptance.conditions import AcceptanceCondition

logger = getLogger(__name__)


# ID: 301ade3a-90a9-4762-bd48-2e20760f437c
class GenerationFailedError(Exception):
    """
    Raised by PromptModelIterativeAgent when the generation budget is exhausted
    without producing accepted code.

    Carries the final violations for diagnostic logging.
    """

    def __init__(
        self,
        step_ref: str,
        attempts: int,
        violations: list[str],
        reason: str = "budget_exhausted",
    ) -> None:
        self.step_ref = step_ref
        self.attempts = attempts
        self.violations = violations
        self.reason = reason
        super().__init__(
            f"Generation failed for {step_ref!r} after {attempts} attempt(s): {reason}"
        )


# ID: 8f90727e-667e-439c-9f71-f710cdc95df5
class PromptModelIterativeAgent:
    """
    Will-tier iterative generation agent for direct PromptModel.invoke() paths.

    Loop: generate → acceptance.evaluate → feed violations back → repeat, up to the
    governed cap in generation_budget.yaml.

    Accepts pre-built context dicts — context preparation (symbol extraction,
    module path derivation) is the caller's responsibility. This agent only
    drives the generate → validate → repair loop.

    ``attempts``, ``tries`` and ``refusals`` describe the latest ``generate`` call:
    how often the model was asked, what came of each try, and what it was told
    after each refused one.
    """

    def __init__(self) -> None:
        self.attempts = 0
        self.tries: list[dict[str, Any]] = []

    @property
    # ID: dd08e8ba-f457-4d4d-8bc5-2e17a1f25e24
    def refusals(self) -> list[str]:
        """The reason of each refused try, in order."""
        return [t["reason"] for t in self.tries if t["result"] == "refused"]

    def _note(
        self,
        result: str,
        check: str = "",
        reason: str = "",
        numbers: dict[str, Any] | None = None,
    ) -> None:
        """Keep what came of the current try: "accepted", "refused" by *check*,
        or "no result" when the AI or a check broke down."""
        entry: dict[str, Any] = {"try": self.attempts, "result": result}
        if check:
            entry["check"] = check
        if reason:
            entry["reason"] = reason
        self.tries.append({**entry, **(numbers or {})})

    # ID: 5658a1c0-597f-47f0-a43e-6af718c497d1
    async def generate(
        self,
        prompt_name: str,
        repair_prompt_name: str,
        context: dict[str, Any],
        target_path: str,
        acceptance: AcceptanceCondition,
        cognitive_service: CognitiveProtocol,
        step_ref: str = "generate",
        task_type: str = "test_generation",
        reply_parser: Callable[[str], str] | None = None,
    ) -> str:
        """
        Run the iterative generate → validate → repair loop.

        Args:
            prompt_name:         Initial generation prompt name (e.g.
                                 "context_aware_test_gen").
            repair_prompt_name:  Repair iteration prompt name (e.g.
                                 "context_aware_test_gen_repair").
            context:             Base context dict for the initial prompt.
                                 Must include all required inputs for prompt_name.
                                 Repair iterations extend this with
                                 violations_summary and previous_code.
            target_path:         Repo-relative path of the file to be written.
                                 Passed to the acceptance condition for path-level
                                 validation.
            acceptance:          Injected AcceptanceCondition (ADR-140 Amendment
                                 2026-07-14, later). Evaluated once per candidate;
                                 a rejection's violation_summary drives the next
                                 repair iteration.
            cognitive_service:   CognitiveProtocol instance for LLM calls.
            step_ref:            Identifier for logging/error attribution.
            task_type:           Budget lookup key in generation_budget.yaml.
            reply_parser:        Reads the code out of a reply that is not fenced
                                 Python. Raises ValueError with a reason the model
                                 can act on; that reason is the next attempt's
                                 feedback. Default: the first ```python fence.

        Returns:
            The first generated code string the acceptance condition accepts.

        Raises:
            GenerationFailedError: If the governed budget is exhausted without
                                   an accepted result, or if the wall-clock cap
                                   is hit, or if the acceptance condition says
                                   that another attempt cannot help.
        """
        self.attempts = 0
        self.tries = []
        start = time.time()
        budget = load_generation_budget().for_task_type(task_type)
        max_iterations = budget.max_iterations
        wall_clock_cap = budget.wall_clock_cap_secs

        logger.info(
            "PromptModelIterativeAgent[%s]: starting — cap=%d iterations, %ds wall-clock",
            step_ref,
            max_iterations,
            wall_clock_cap,
        )

        # Load initial prompt and acquire the LLM client.
        try:
            model = PromptModel.load(prompt_name)
            generator = await cognitive_service.aget_client_for_role(
                model.manifest.role
            )
        except Exception as exc:
            logger.error(
                "PromptModelIterativeAgent[%s]: failed to load prompt/client: %s",
                step_ref,
                exc,
            )
            raise GenerationFailedError(
                step_ref=step_ref,
                attempts=0,
                violations=[],
                reason=f"prompt_or_client_init_failed: {exc}",
            ) from exc

        previous_code: str | None = None
        last_violations: list[str] = []
        last_violation_summary = ""

        for attempt in range(max_iterations):
            is_repair = attempt > 0
            self.attempts = attempt + 1
            unusable: str | None = None

            # Invoke LLM — initial or repair prompt.
            try:
                if is_repair:
                    repair_model = PromptModel.load(repair_prompt_name)
                    raw_response = await asyncio.wait_for(
                        repair_model.invoke(
                            context={
                                **context,
                                "violations_summary": last_violation_summary,
                                "previous_code": previous_code or "",
                            },
                            client=generator,
                            user_id=f"{step_ref}_repair",
                        ),
                        timeout=wall_clock_cap,
                    )
                else:
                    raw_response = await asyncio.wait_for(
                        model.invoke(
                            context=context,
                            client=generator,
                            user_id=step_ref,
                        ),
                        timeout=wall_clock_cap,
                    )
            except PromptInputError as exc:
                # Raised before the call: this was no try (#1720).
                self.attempts = attempt
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt,
                    violations=last_violations,
                    reason=f"prompt_does_not_fit: {exc}",
                ) from exc
            except TimeoutError:
                logger.warning(
                    "PromptModelIterativeAgent[%s]: wall-clock cap hit on attempt %d/%d "
                    "(%.1fs elapsed)",
                    step_ref,
                    attempt + 1,
                    max_iterations,
                    time.time() - start,
                )
                self._note(
                    "no result", "AI call", f"no answer within {wall_clock_cap}s"
                )
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt + 1,
                    violations=last_violations,
                    reason="wall_clock_cap_exceeded",
                )
            except Exception as exc:
                if reply_parser is not None and isinstance(exc, OutputContractError):
                    raw_response, unusable = exc.response, str(exc)
                else:
                    logger.error(
                        "PromptModelIterativeAgent[%s]: LLM invocation failed on "
                        "attempt %d: %s",
                        step_ref,
                        attempt + 1,
                        exc,
                    )
                    self._note("no result", "AI call", str(exc))
                    raise GenerationFailedError(
                        step_ref=step_ref,
                        attempts=attempt + 1,
                        violations=last_violations,
                        reason=f"llm_invocation_failed: {exc}",
                    ) from exc

            # Read the code out of the reply.
            generated_code = ""
            unusable_id = "output.unusable_reply"
            if reply_parser is None:
                generated_code = extract_from_fences(raw_response) or ""
                if not generated_code:
                    unusable = "LLM response contained no ```python fences"
                    unusable_id = "output.no_code_fence"
            elif unusable is None:
                try:
                    generated_code = reply_parser(raw_response)
                except ValueError as exc:
                    unusable = str(exc)

            if unusable is not None:
                last_violation_summary = unusable
                last_violations = [unusable_id if reply_parser is None else unusable]
                previous_code = raw_response[:500]
                self._note("refused", "reply", unusable)
                if attempt < max_iterations - 1:
                    logger.warning(
                        "PromptModelIterativeAgent[%s]: unusable reply on attempt "
                        "%d/%d (%s) — retrying",
                        step_ref,
                        attempt + 1,
                        max_iterations,
                        unusable,
                    )
                    continue
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt + 1,
                    violations=last_violations,
                    reason=unusable_id.removeprefix("output."),
                )

            # Acceptance evaluation (ADR-140 Amendment 2026-07-14, later).
            try:
                acceptance_result = await acceptance.evaluate(generated_code)
            except Exception as exc:
                logger.error(
                    "PromptModelIterativeAgent[%s]: acceptance.evaluate raised on "
                    "attempt %d: %s",
                    step_ref,
                    attempt + 1,
                    exc,
                    exc_info=True,
                )
                self._note("no result", "acceptance", f"the check broke down: {exc}")
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt + 1,
                    violations=last_violations,
                    reason=f"acceptance_evaluate_raised: {exc}",
                ) from exc

            # A condition of another kind may give neither of the two.
            numbers = getattr(acceptance_result, "numbers", None)
            if acceptance_result.accepted:
                self._note("accepted", numbers=numbers)
                if attempt > 0:
                    logger.info(
                        "PromptModelIterativeAgent[%s]: accepted on attempt %d/%d",
                        step_ref,
                        attempt + 1,
                        max_iterations,
                    )
                return generated_code

            # Rejected — accumulate violations for the repair prompt.
            last_violation_summary = acceptance_result.violation_summary
            last_violations = acceptance_result.violations or [
                acceptance_result.violation_summary
            ]
            previous_code = generated_code
            self._note(
                "refused",
                getattr(acceptance_result, "check", "") or "acceptance",
                last_violation_summary,
                numbers,
            )

            # A condition that says nothing about it means yes.
            if not getattr(acceptance_result, "retryable", True):
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt + 1,
                    violations=last_violations,
                    reason="acceptance_stopped",
                )

            if attempt == max_iterations - 1:
                raise GenerationFailedError(
                    step_ref=step_ref,
                    attempts=attempt + 1,
                    violations=last_violations,
                    reason="acceptance_rejected",
                )

            logger.info(
                "PromptModelIterativeAgent[%s]: attempt %d/%d — %d violation(s), "
                "retrying with this feedback:\n%s",
                step_ref,
                attempt + 1,
                max_iterations,
                len(last_violations),
                last_violation_summary,
            )

        # Should not reach here (loop always breaks or raises), but satisfy type checker.
        raise GenerationFailedError(
            step_ref=step_ref,
            attempts=max_iterations,
            violations=last_violations,
            reason="budget_exhausted",
        )
