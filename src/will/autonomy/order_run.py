# src/will/autonomy/order_run.py
"""From a plan to a proposal that carries the code (#1728).

Each step is an existing part: CodeGenerationPhase writes the files, the draft
patch service makes one patch of them, ``assisted.validate_diff`` (general
mode) checks source and tests together, and ``submit_producer_change`` records
the pending proposal. Nothing is written to the checkout; approval and
execution come later and elsewhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from body.services.draft_patch_service import build_draft_patch
from body.services.fix_run_service import submit_and_persist_fix
from shared.infrastructure.intent.test_coverage_paths import is_test_file
from shared.logger import getLogger
from shared.models.execution_models import ExecutionTask
from shared.models.validated_remediation_candidate import CandidateConstructionError
from will.autonomy.goal_proposal_reasons import GOAL_PROPOSAL_CREATED_BY, goal_run_ref
from will.autonomy.plan_to_proposal import PlanConversionRefused, check_order_plan
from will.autonomy.producer_submission import (
    ProducerSubmissionError,
    submit_producer_change,
)
from will.orchestration.workflow_orchestrator import WorkflowContext
from will.phases.code_generation_phase import CodeGenerationPhase


if TYPE_CHECKING:
    from shared.context import CoreContext

logger = getLogger(__name__)


@dataclass
# ID: 63154840-623f-4243-9708-e88e1de75a96
class OrderResult:
    """How an order ended. ``proposal_id`` is None when CORE could not solve
    it; then ``reason`` and ``detail`` say why. ``tried`` is what was done."""

    proposal_id: str | None = None
    reason: str | None = None
    detail: str = ""
    tried: dict[str, Any] = field(default_factory=dict)


class _NotSolvedError(Exception):
    """CORE could not solve the order."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


# ID: d589b996-4619-439f-b4ff-8727a78aeef1
async def solve_order(
    context: CoreContext,
    *,
    goal: str,
    workflow_type: str,
    run_id: str,
    plan: list[ExecutionTask],
) -> OrderResult:
    """Write, check and submit what *plan* describes. Never raises for a
    change that does not work: that is an answer, not a fault."""
    result = OrderResult(
        tried={
            "steps": [
                {"action": t.action, "file": t.params.file_path, "step": t.step}
                for t in plan
            ]
        }
    )
    try:
        result.proposal_id = await _solve(
            context, goal, workflow_type, run_id, plan, result.tried
        )
    except _NotSolvedError as exc:
        result.reason, result.detail = exc.reason, str(exc)
    return result


async def _solve(
    context: CoreContext,
    goal: str,
    workflow_type: str,
    run_id: str,
    plan: list[ExecutionTask],
    tried: dict[str, Any],
) -> str:
    try:
        check_order_plan(
            plan,
            workflow_type=workflow_type,
            repo_root=Path(context.git_service.repo_path),
        )
    except PlanConversionRefused as exc:
        raise _NotSolvedError("plan_refused", str(exc)) from exc

    git = context.git_service
    base_sha = git.get_current_commit()
    paths = sorted({str(task.params.file_path) for task in plan})
    # The author reads the checkout; the patch starts from the commit.
    unsaved = [path for path in paths if git.changed_paths(path)]
    if unsaved:
        raise _NotSolvedError(
            "uncommitted_changes",
            f"these files have changes that are not committed: {', '.join(unsaved)}",
        )

    files = await _write_code(context, goal, workflow_type, plan, tried)
    try:
        patch = await build_draft_patch(git, files, base_sha)
    except Exception as exc:
        raise _NotSolvedError(
            "patch_failed", f"no patch could be made of the drafts: {exc}"
        ) from exc
    if not patch.strip():
        raise _NotSolvedError("no_change", "the drafted files change nothing")
    # On a refusal this is the only copy of what was checked.
    tried["patch"] = patch

    validation_run_id, checked = await submit_and_persist_fix(
        context=context,
        fix_id="assisted.validate_diff",
        write=True,
        params={"patch": patch, "general": True, "base_sha": base_sha},
        requested_by="goal_execution",
    )
    tried["validation_run_id"] = validation_run_id
    tried["checks"] = checked.data.get("validation_results") or {}
    if not checked.ok:
        raise _NotSolvedError(
            "checks_failed",
            str(checked.data.get("error") or "the checks did not pass"),
        )

    try:
        submitted = await submit_producer_change(
            patch=patch,
            validation_run_id=validation_run_id,
            goal=goal,
            # ADR-168 Amendment 2026-10-10 A2: a goal is a governor request,
            # recorded verbatim; CORE's planner/coder writes the bytes.
            anchor_kind="governor_request",
            anchor_refs=[goal, goal_run_ref(run_id)],
            producer="core:goal_execution",
            created_by=GOAL_PROPOSAL_CREATED_BY,
        )
    except (ProducerSubmissionError, CandidateConstructionError) as exc:
        raise _NotSolvedError("submission_refused", str(exc)) from exc
    # The proposal holds the patch now.
    del tried["patch"]
    tried["scope_files"] = submitted["scope_files"]
    return str(submitted["proposal_id"])


async def _write_code(
    context: CoreContext,
    goal: str,
    workflow_type: str,
    plan: list[ExecutionTask],
    tried: dict[str, Any],
) -> dict[str, str]:
    """The complete text of every planned file, source before tests, so that
    each test is written for and run against the drafted source."""
    workflow = WorkflowContext(goal=goal, workflow_type=workflow_type, write=False)
    workflow.results["planning"] = {
        "execution_plan": sorted(
            plan, key=lambda task: is_test_file(str(task.params.file_path))
        )
    }
    try:
        phase = await CodeGenerationPhase(context).execute(workflow)
    except Exception as exc:
        logger.warning("order: code generation failed", exc_info=True)
        raise _NotSolvedError(
            "code_generation_failed", f"{type(exc).__name__}: {exc}"
        ) from exc

    detailed_plan = phase.data.get("detailed_plan")
    if detailed_plan is None:
        raise _NotSolvedError(
            "code_generation_failed", phase.error or "no code was written"
        )
    tried["drafts"] = phase.data.get("work_directory")
    failed = [
        f"{step.params.get('file_path')}: "
        f"{(step.metadata.get('sensation') or {}).get('error') or 'no code'}"
        for step in detailed_plan.steps
        if step.metadata.get("generation_failed") or not step.params.get("code")
    ]
    if failed:
        stopped = [
            f"answer {number}: {answer.why_stopped()}"
            for step in detailed_plan.steps
            for number, answer in enumerate(step.metadata.get("answers") or [], 1)
        ]
        failed.append(f"Why the AI stopped: {'; '.join(stopped) or 'no answer'}")
        failed.append(
            "Everything the AI wrote, the failed draft too, is in "
            f"{context.git_service.repo_path}/{tried['drafts']}"
        )
        raise _NotSolvedError("code_generation_failed", "\n".join(failed))
    if len(detailed_plan.steps) != len(plan):
        raise _NotSolvedError(
            "code_generation_failed", "not every planned step was written"
        )
    return {
        step.params["file_path"]: step.params["code"] for step in detailed_plan.steps
    }
