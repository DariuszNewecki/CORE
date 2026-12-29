# src/will/remediation/acceptance.py
"""
Decides whether one attempt at a repair is good enough (#1684).

The ceremony's checks in their fixed order: lost code and guessed names, Crate, alignment, Canary,
patch, assisted.validate_diff. A refusal says whether another attempt can help.
It cannot when the check itself broke down, or when the cause lies outside the
file under repair.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from body.atomic.validation_details import describe_findings, failure_message
from body.services.fix_run_service import submit_and_persist_fix
from body.validators.code_loss import LossLimits, find_lost_code
from body.validators.guessed_names import find_new_lookups
from will.agents.acceptance.conditions import AcceptanceResult

from .models import _RemediationPlan


if TYPE_CHECKING:
    from .crate_canary import CrateCanaryMixin


def _refused(reason: str, *, retryable: bool = True) -> AcceptanceResult:
    return AcceptanceResult(
        accepted=False,
        violation_summary=reason,
        violations=[reason],
        retryable=retryable,
    )


def _stop(reason: str) -> AcceptanceResult:
    return _refused(reason, retryable=False)


_NO_CHANGE = (
    "The fix changes nothing: the file is the same as the original. "
    "The violations are still there."
)


# ID: b9601fad-cfc9-43aa-8863-2440c4bbf9e2
class RepairAcceptanceCondition:
    """
    AcceptanceCondition for RemediationCeremony. After an accepted attempt,
    ``patch`` and ``validation_run_id`` are that attempt's.
    """

    def __init__(
        self,
        steps: CrateCanaryMixin,
        core_context: Any,
        plan: _RemediationPlan,
        rule_ids: list[str],
        limits: LossLimits,
    ) -> None:
        self._steps = steps
        self._ctx = core_context
        self._plan = plan
        self._rule_ids = rule_ids
        self._limits = limits
        self.patch = ""
        self.validation_run_id = ""

    # ID: a2ecda4a-b436-4157-9a34-b98b88dff29d
    async def evaluate(self, code: str) -> AcceptanceResult:
        """Run every check on *code*, the complete repaired file."""
        plan = self._plan
        if code.strip() == plan.original_source.strip():
            return _refused(_NO_CHANGE)

        problems = self._lost_or_guessed(code)
        if problems:
            return _refused("\n\n".join(problems))

        crate_id = await self._steps._pack_crate(plan.file_path, code)
        if crate_id is None:
            return _stop("Crate creation failed")
        await self._steps._align_staged_file(crate_id, plan.file_path)

        refusal = await self._canary_refusal(crate_id)
        if refusal is not None:
            return refusal

        patch = await self._steps._generate_patch(
            plan.file_path, crate_id, plan.baseline_sha
        )
        if patch is None:
            return _stop("The candidate diff could not be made.")
        if not patch:
            return _refused(_NO_CHANGE)

        return await self._validate(patch)

    def _lost_or_guessed(self, code: str) -> list[str]:
        """What the text of the fix alone shows to be wrong, all of it at once."""
        original = self._plan.original_source
        problems = []
        losses = find_lost_code(original, code, self._limits)
        if losses:
            problems.append(
                "The fix removes code that must stay:\n"
                + "\n".join(f"- {loss}" for loss in losses)
                + "\nStart from the current source, keep all of this code under the "
                "same names, and resolve the violations without deleting it."
            )
        lookups = find_new_lookups(original, code)
        if lookups:
            problems.append(
                "The fix looks names up instead of calling them:\n"
                + "\n".join(f"- {lookup}" for lookup in lookups)
                + "\nCall the member directly, as in object.member(...). Use only "
                "members that the context shows or the current source uses; if it "
                "shows none that fits, the object does not have it."
            )
        return problems

    async def _canary_refusal(self, crate_id: str) -> AcceptanceResult | None:
        canary = await self._steps._run_canary(crate_id)
        if canary.passed:
            return None
        found = describe_findings(canary.blocking)
        if not canary.ran:
            return _stop(f"Canary could not run for crate {crate_id}: {found}")
        own = [f for f in canary.blocking if f.file_path == self._plan.file_path]
        if not own:
            return _stop(
                f"Canary failed for crate {crate_id}, with no blocking finding in "
                f"{self._plan.file_path}: {found or 'no blocking finding at all'}"
            )
        return _refused(
            "The audit of the whole project with this fix in it still blocks:\n"
            + describe_findings(own)
        )

    async def _validate(self, patch: str) -> AcceptanceResult:
        """ADR-154 D1: fail-closed. D2's build_validated_candidate re-reads a
        completed assisted.validate_diff row from core.fix_runs and never trusts
        an in-memory result, so this goes through the persisted service instead
        of the executor."""
        run_id, result = await submit_and_persist_fix(
            context=self._ctx,
            fix_id="assisted.validate_diff",
            write=True,
            params={
                "patch": patch,
                "finding_rules": self._rule_ids,
                "subject_files": [self._plan.file_path],
                "base_sha": self._plan.baseline_sha,
            },
        )
        if result.ok:
            self.patch, self.validation_run_id = patch, run_id
            return AcceptanceResult(accepted=True, violation_summary="")

        details = result.data.get("failure_details")
        reason = f"assisted.validate_diff failed (validation_run_id={run_id}): "
        if not details or result.data.get("checks_not_run"):
            # No detail per check: the run ended before it judged the change
            # (patch does not apply, an engine it may not judge, a crash).
            return _stop(
                reason + str(result.data.get("error") or "validation did not pass")
            )
        return _refused(reason + "\n" + failure_message(details))
