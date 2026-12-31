# src/will/workers/goal_execution_worker.py
"""
GoalExecutionWorker - executes one authorized goal-driven CORE workflow.

Responsibility: own the execution of a single goal-driven WorkflowOrchestrator
run as this Worker's declared unit of constitutional work, and record its
full lifecycle (start, plan, outcome, refusal/failure, or explicit
unavailability) to the Blackboard so an independent reader can reconstruct
the run without relying on process logs.

Constitutional standing:
- Declaration:      .intent/workers/goal_execution_worker.yaml
- Class:            acting
- Phase:            execution
- Permitted tools:  see declaration (the union of action_ids reachable from
                     the refactor_modularity / coverage_remediation workflows)
- Approval:         not declared on this Worker's own YAML — `Worker.
                     approval_required` still has no enforced meaning here
                     (verified: no code reads it off a Worker instance).
                     `Proposal.approval_required` is a separate, unrelated
                     field on the Proposal objects this worker now creates
                     in `create_proposal_only` mode (ADR-160 D3) — see
                     `.intent/workers/violation_remediator.yaml`'s
                     `permitted_tools: []` for the established precedent
                     that Proposal creation is not gated by this
                     declaration's `permitted_tools` field.

LAYER: will/workers — acting worker. Receives CoreContext + the per-call goal
via constructor (one instance per invocation; not scheduler-polled — see
`implementation.requires_dedicated_process` omission in the declaration,
which is a daemon-process-topology concept per ADR-081 that does not apply
to a worker constructed ad hoc by a caller, never registered on a polling
schedule).

`develop_from_goal` (will/autonomy/autonomous_developer.py) is a thin
compatibility shim over this Worker: it constructs one instance per call and
awaits `start()`, which owns registration, the liveness lease, the silence
invariant, and uncaught-error Blackboard reporting (shared/workers/base.py).
This worker's `run()` does not merely wrap that lifecycle for logging
access — it performs the actual WorkflowOrchestrator execution.

Correlation: one `run_id` is minted per execution via the existing
`shared.activity_logging.activity_run` context manager, which also binds it
into the `_current_run_id` contextvar for the duration of the run. This is
the same contextvar `ActionAuditRecorder.record` reads (as a fallback behind
the currently-always-absent `CoreContext.session_id`) when stamping
`core.action_results.action_metadata` — so every action this run performs
is correlated to this run's Blackboard evidence with no new column and no
duplicated persistence.

Out of scope for this worker (ADR-159 D4 / #872): external-target binding,
target reconnaissance/comprehension. This worker executes exactly what
`develop_from_goal` already executed today (CORE-internal goal, direct
ActionExecutor calls) — it adds reconstructable evidence around that
existing, already-governor-gated path; it does not change what that path is
authorized to do.

ADR-160 D3 (`create_proposal_only=True`, opt-in, default False): an order. The
goal is planned via `PlannerAgent`; `will.autonomy.order_run` has the code
written, makes one patch of it, checks that patch and submits it as a PENDING
proposal (#1728). Nothing is written to the checkout in this mode.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from shared.activity_logging import activity_run
from shared.exceptions import GovernanceInstrumentError
from shared.infrastructure.llm.spend_meter import Spend, measure_spend
from shared.logger import getLogger
from shared.models.workflow_models import PhaseResult, PhaseWorkflowResult
from shared.workers.base import Worker
from will.orchestration.goal_run_probes import run_and_record_probes
from will.orchestration.goal_run_records import (
    blackboard_safe,
    planner_decisions,
    post_decision_records,
    post_finding_records,
    post_reconnaissance_records,
)
from will.orchestration.phase_registry import PhaseRegistry
from will.orchestration.planner_readiness import (
    probe_planner_readiness,
    resolve_brain_services,
)
from will.orchestration.workflow_orchestrator import WorkflowOrchestrator


logger = getLogger(__name__)


# ID: ed11bc55-9c7a-4a95-a953-1ce16023104a
class GoalExecutionWorker(Worker):
    """
    Acting worker. Executes exactly one goal-driven CORE workflow via
    WorkflowOrchestrator and records its lifecycle to the Blackboard.

    One instance per invocation — constructed by the caller (today, only
    `develop_from_goal`) with the goal/workflow/write bound at construction
    time, then driven through the normal `Worker.start()` lifecycle.

    `create_proposal_only=True` (ADR-160 D3, opt-in, default False): an order;
    it ends in a PENDING proposal that carries the code CORE wrote, or in a
    recorded reason why not. The checkout is not written to.

    `probes=True` (#895 U3, ADR-159 §A7): run the apparatus-integrity probes
    I-5/I-6 right after the start record; see `will.orchestration.goal_run_probes`.
    """

    declaration_name = "goal_execution_worker"

    def __init__(
        self,
        *,
        context: Any,
        goal: str,
        workflow_type: str,
        write: bool = False,
        task_id: str | None = None,
        repo_root: Path | None = None,
        create_proposal_only: bool = False,
        probes: bool = False,
    ) -> None:
        super().__init__(repo_root=repo_root)
        self._context = context
        self.goal = goal
        self.workflow_type = workflow_type
        self.write = write
        self.task_id = task_id
        self.create_proposal_only = create_proposal_only
        self.probes = probes
        self.probe_records: list[dict[str, Any]] = []
        self.run_id: str | None = None
        self.result: PhaseWorkflowResult | None = None
        # #894 Unit 3: set when the apparatus could not run the goal at all
        # (planner prompt or cognitive-role client unobtainable). Recorded on
        # the Blackboard as goal_run.<run_id>.outcome via post_unavailable;
        # develop_from_goal turns it into its stable "UNAVAILABLE: ..." message.
        self.unavailable_reason: str | None = None
        self.proposal_id: str | None = None
        self.proposal_approval_required: bool | None = None
        # What the order's AI calls cost; nothing until the first one.
        self.spend = Spend()

    # ID: 44bb5768-ff92-4abf-9883-0064e6d145a2
    async def run(self) -> None:
        """Execute this Worker's one goal-driven workflow run to completion."""
        with activity_run(
            workflow_id=f"goal_execution.{self.workflow_type}",
            details={"goal": self.goal, "write": self.write, "task_id": self.task_id},
        ) as activity:
            run_id = activity.run_id
            self.run_id = run_id

            start_payload: dict[str, Any] = {
                "run_id": run_id,
                "goal": self.goal,
                "workflow_type": self.workflow_type,
                "write": self.write,
                "task_id": self.task_id,
                "started_at": datetime.now(UTC).isoformat(),
                "action_results_correlation_key": run_id,
            }
            # Resolve the vector store BEFORE the run's identity is written:
            # `policy_counsel` below states what this run actually planned
            # with, so the resolution attempt has to precede the record, not
            # follow it. (Was after the start report; a bound run whose
            # registry still resolved CORE's own Qdrant then recorded
            # "unavailable" while PARSE queried it -- #894 ruling C live run.)
            if self._context.qdrant_service is None:
                try:
                    self._context.qdrant_service = (
                        await self._context.registry.get_qdrant_service()
                    )
                except Exception as exc:
                    logger.warning(
                        "Could not resolve qdrant_service from registry: %s", exc
                    )

            # #894 Unit 3: carry the binding facts when the context has them;
            # a CORE-internal run's payload is unchanged (key omitted, not null).
            binding = getattr(self._context, "target_binding", None)
            if binding is not None:
                start_payload["target_binding"] = binding.to_payload()
                # Ruling C (2026-09-15): an external run has no target-bound
                # policy-vector store (QDRANT_URL is bound empty for it); say
                # so on the run's own identity. Recorded only when a binding
                # is present so an internal Qdrant outage never changes an
                # internal run's payload.
                if self._context.qdrant_service is None:
                    start_payload["policy_counsel"] = (
                        "unavailable — no target-bound policy-vector store"
                    )
            await self.post_report(f"goal_run.{run_id}.start", start_payload)

            if self.create_proposal_only:
                from will.autonomy.plan_to_proposal import (
                    PlanConversionRefused,
                    refuse_workflow,
                )

                try:
                    refuse_workflow(self.workflow_type)
                except PlanConversionRefused as refusal:
                    await self._end_without_proposal(
                        run_id,
                        reason="workflow_cannot_become_proposal",
                        detail=str(refusal),
                    )
                    return

            # #895 U3: apparatus probes I-5/I-6 run after the identity record and
            # before anything else; a failed probe ends the run (fail closed).
            if self.probes and not await run_and_record_probes(self, run_id):
                return

            path_resolver = getattr(self._context, "path_resolver", None)
            if not path_resolver:
                await self.post_unavailable(
                    f"goal_run.{run_id}.outcome",
                    reason="path_resolver_missing",
                    detail={
                        "run_id": run_id,
                        "goal": self.goal,
                        "workflow_type": self.workflow_type,
                    },
                )
                raise RuntimeError(
                    "PathResolver not found in CoreContext. "
                    "Ensure src/body/infrastructure/bootstrap.py has been updated to v2.6."
                )

            # Vector store was resolved above, before the identity record.
            await resolve_brain_services(self._context)

            # #894 Unit 3 (item 3 of the ADR-159 remediation scope): explicit
            # unavailability is CORE's own record, not the apparatus's. If the
            # planner cannot obtain its prompt or its cognitive-role client,
            # record goal_run.<run_id>.outcome as an unavailable instrument
            # result and stop -- distinct from a run that planned and failed.
            reason = await probe_planner_readiness(self._context)
            if reason is not None:
                self.unavailable_reason = reason
                await self.post_unavailable(
                    f"goal_run.{run_id}.outcome",
                    reason="planner_unavailable",
                    detail={
                        "run_id": run_id,
                        "goal": self.goal,
                        "workflow_type": self.workflow_type,
                        "detail": reason,
                        "outcome": "unavailable",
                    },
                )
                self.result = PhaseWorkflowResult(
                    ok=False, phase_results=[], workflow_type=self.workflow_type
                )
                return

            if self.create_proposal_only:
                await self._run_create_proposal_only(run_id)
                return

            phase_registry = PhaseRegistry(self._context, path_resolver)
            orchestrator = WorkflowOrchestrator(phase_registry, path_resolver)

            try:
                result = await orchestrator.execute_goal(
                    goal=self.goal,
                    workflow_type=self.workflow_type,
                    write=self.write,
                )
            except Exception as exc:
                await self.post_observation(
                    f"goal_run.{run_id}.outcome",
                    {
                        "run_id": run_id,
                        "goal": self.goal,
                        "workflow_type": self.workflow_type,
                        "ok": False,
                        "error": str(exc),
                    },
                    status="abandoned",
                )
                raise

            self.result = result

            plan_data = blackboard_safe(
                next((p.data for p in result.phase_results if p.name == "parse"), {})
            )
            phase_summary = [
                {
                    "name": p.name,
                    "ok": p.ok,
                    "duration_sec": p.duration_sec,
                    "error": p.error,
                }
                for p in result.phase_results
            ]

            # Reconnaissance happened before planning, so it is recorded on the
            # run's identity whether or not the run went on to succeed.
            await post_reconnaissance_records(self, run_id, plan_data)
            await post_decision_records(self, run_id, plan_data)
            await post_finding_records(self, run_id, result)

            if result.ok:
                await self.post_report(
                    f"goal_run.{run_id}.outcome",
                    {
                        "run_id": run_id,
                        "ok": True,
                        "workflow_type": result.workflow_type,
                        "plan": plan_data,
                        "phases": phase_summary,
                        "duration_sec": result.total_duration,
                        "action_results_correlation_key": run_id,
                    },
                )
                return

            failed_phase = next((p for p in result.phase_results if not p.ok), None)
            if failed_phase is not None:
                await self.post_observation(
                    f"goal_run.{run_id}.outcome",
                    {
                        "run_id": run_id,
                        "ok": False,
                        "failed_phase": failed_phase.name,
                        "reason": failed_phase.error,
                        "plan": plan_data,
                        "phases": phase_summary,
                        "duration_sec": result.total_duration,
                    },
                    status="abandoned",
                )
            else:
                # Every phase reported ok, but the workflow's own declared
                # success_criteria were not met — no phase-level reason
                # exists to report. Naming this "unavailable" rather than
                # inventing a reason is the honest choice.
                await self.post_unavailable(
                    f"goal_run.{run_id}.outcome",
                    reason="success_criteria_not_met_no_phase_reason",
                    detail={
                        "run_id": run_id,
                        "plan": plan_data,
                        "phases": phase_summary,
                        "duration_sec": result.total_duration,
                    },
                )

    # ID: a1fb17c6-a4a7-4503-9103-491b28305c2d
    async def _run_create_proposal_only(self, run_id: str) -> None:
        """An order: plan it, write the code, check it, submit it (#1728).

        `will.autonomy.order_run` does the last three. `WorkflowOrchestrator`
        is never reached and nothing is written to the checkout, whatever
        `self.write` says. Approval and execution are a separate, later,
        Governor-triggered step.

        Every exit is either a PENDING proposal that carries the patch + a
        `post_report` outcome, or a refusal + a `post_observation` outcome.
        The planner's decisions are posted first, so they are kept when the
        order fails and are there before anyone can see the proposal, which
        names the run (#905).
        """
        from body.services.service_registry import service_registry
        from will.autonomy.daily_spend_cap import refuse_when_order_cap_reached

        try:
            async with service_registry.session() as session:
                await refuse_when_order_cap_reached(session)
        except GovernanceInstrumentError as refusal:
            await self._end_without_proposal(
                run_id, reason="daily_limit_reached", detail=refusal.reason
            )
            return

        with measure_spend() as self.spend:
            await self._plan_and_solve(run_id)

    async def _plan_and_solve(self, run_id: str) -> None:
        from will.agents.planner_agent import PlannerAgent
        from will.autonomy.order_run import solve_order
        from will.autonomy.plan_to_proposal import order_planning_note

        repo_path = Path(self._context.git_service.repo_path)
        note = order_planning_note(self.goal, repo_path)
        planner = None
        plan = None
        failure = ""
        try:
            planner = PlannerAgent(
                cognitive_service=self._context.cognitive_service,
                repo_path=repo_path,
                qdrant_service=getattr(self._context, "qdrant_service", None),
            )
            plan = await planner.create_execution_plan(self.goal, note)
        except Exception as exc:
            failure = str(exc)
        await post_decision_records(
            self, run_id, {"decisions": planner_decisions(planner)}
        )
        if plan is None:
            await self._end_without_proposal(
                run_id, reason="planning_failed", detail=failure, tried={}
            )
            return

        solved = await solve_order(
            self._context,
            goal=self.goal,
            workflow_type=self.workflow_type,
            run_id=run_id,
            plan=plan,
        )
        if solved.proposal_id is None:
            await self._end_without_proposal(
                run_id,
                reason=str(solved.reason),
                detail=solved.detail,
                tried=solved.tried,
            )
            return

        self.proposal_id = solved.proposal_id
        # submit_producer_change: approval is always required.
        self.proposal_approval_required = True
        await self.post_report(
            f"goal_run.{run_id}.outcome",
            {
                "run_id": run_id,
                "ok": True,
                "mode": "create_proposal_only",
                "goal": self.goal,
                "workflow_type": self.workflow_type,
                "proposal_id": self.proposal_id,
                "approval_required": True,
                "ai_cost": self.spend.as_payload(),
                **solved.tried,
                "action_results_correlation_key": run_id,
            },
        )
        self._set_order_result(ok=True, data={"proposal_id": self.proposal_id})

    # ID: 1b723894-67d2-48d4-9d20-51215c9a4456
    async def _end_without_proposal(
        self,
        run_id: str,
        *,
        reason: str,
        detail: str,
        tried: dict[str, Any] | None = None,
    ) -> None:
        """Record why an order gave no proposal. *tried* is None when the
        order was refused before CORE started on it."""
        started = tried is not None
        await self.post_observation(
            f"goal_run.{run_id}.outcome",
            {
                "run_id": run_id,
                "ok": False,
                "outcome": "could_not_solve" if started else "not_started",
                "mode": "create_proposal_only",
                "goal": self.goal,
                "workflow_type": self.workflow_type,
                "reason": reason,
                "detail": detail,
                "tried": tried or {},
                "ai_cost": self.spend.as_payload(),
            },
            status="abandoned",
        )
        self._set_order_result(
            ok=False,
            error=f"{'could not solve' if started else 'not started'}: {detail}",
        )

    def _set_order_result(
        self, *, ok: bool, error: str = "", data: dict[str, Any] | None = None
    ) -> None:
        self.result = PhaseWorkflowResult(
            ok=ok,
            workflow_type=self.workflow_type,
            phase_results=[
                PhaseResult(
                    name="create_proposal",
                    ok=ok,
                    error=error,
                    data=data or {},
                    duration_sec=0.0,
                )
            ],
            total_duration=0.0,
        )
