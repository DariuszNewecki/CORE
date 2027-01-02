# src/will/workers/proposal_consumer_worker.py
"""
ProposalConsumerWorker - A3 Autonomous Proposal Execution Worker.

Responsibility: Poll for APPROVED proposals, execute them via
ProposalExecutor, and post blackboard reports.

This is the A3 unlock — it closes the loop:
  ViolationRemediatorWorker creates proposals
      ↓
  ProposalConsumerWorker (THIS WORKER) executes them
      ↓
  AuditViolationSensor confirms violations resolved

Constitutional standing:
- Declaration:      .intent/workers/proposal_consumer_worker.yaml
- Class:            acting
- Phase:            execution
- Permitted tools:  crate.create, canary.validate, crate.apply, git.commit
- Approval:         false — only executes already-approved proposals

LAYER: will/workers — acting worker. Receives CoreContext via constructor.
All src/ writes delegated to ProposalExecutor → ActionExecutor → Crate → Canary.

The post-execution side-effects (forwarding action findings_to_post,
emitting `python::test.coverage::*` findings for changed src/*.py files,
posting scope-collision yields) live in proposal_consumer_effects.py. The §7a revival contract (revive deferred
findings + post revival report when a proposal terminates
non-successfully) lives in proposal_consumer_revival.py. The upstream sync
and test delivery run before each cycle live in proposal_consumer_upkeep.py.
The dispatch shell below stays focused on polling, executor invocation, and run
accounting.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from shared.exceptions import GovernanceInstrumentError
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.infrastructure.principal_binding import GOVERNOR
from shared.logger import getLogger
from shared.workers.base import Worker
from will.autonomy.alarms import close_alarm
from will.autonomy.daily_spend_cap import INSTRUMENT as SPEND_CAP_INSTRUMENT
from will.autonomy.daily_spend_cap import (
    TEST_GEN_FLOW,
    is_test_generation,
    refuse_when_daily_spend_cap_reached,
)
from will.autonomy.proposal_consumer_effects import (
    apply_success_effects,
    summarize_flow_step_failures,
)
from will.autonomy.proposal_consumer_revival import (
    mark_proposal_failed,
    release_executing_proposals,
    report_revival,
    revive_and_report,
)
from will.autonomy.proposal_consumer_upkeep import deliver_tests, sync_upstream
from will.autonomy.test_generation_model import (
    PROMPT_INSTRUMENT,
    refuse_when_ai_cannot_be_asked,
    refuse_when_no_model,
)


logger = getLogger(__name__)

# Conservative — each proposal may touch multiple files
_CFG = load_operational_config().workers.proposal_consumer
_SPEND_CAP_ALARM = "test_generation.daily_spend_cap_reached"
_ALARM_LIMIT = 1000


# ID: aeb11b94-471b-4caf-a84f-faa28f0f40fd
class ProposalConsumerWorker(Worker):
    """
    Acting worker. Polls for APPROVED proposals and executes them via
    ProposalExecutor with write=True.

    Only executes proposals already in APPROVED status — it never approves
    anything itself. Proposals with approval_required=True must be approved
    by a human before this worker will touch them.

    Posts a blackboard report after each run with execution results.
    """

    declaration_name = "proposal_consumer_worker"

    def __init__(
        self, core_context: Any, declaration_name: str = "", **kwargs: Any
    ) -> None:
        super().__init__(declaration_name=declaration_name)
        self._ctx = core_context

    # ID: 362177ba-db94-496f-8f04-60074ec6014b
    async def run(self) -> None:
        """
        Poll for APPROVED proposals and execute them.

        1. Load approved proposals (up to _CFG.claim_limit)
        2. For each: execute via ProposalExecutor(write=True) and route
           the outcome to the appropriate post-execution collaborator
        3. Post blackboard report with results
        """
        await self.post_heartbeat()

        await self._sync_upstream()
        await self._deliver_tests()

        # Governor redesign 2026-10-12: screen what waits for the governor
        # (pre-approval run, 72h expiry) before executing approved work.
        from will.autonomy.pending_proposal_gate import screen_pending_proposals

        try:
            screened = await screen_pending_proposals(self._ctx, self.worker_uuid)
        except Exception as exc:
            # The gate never blocks executing approved work; it retries next cycle.
            logger.warning("ProposalConsumerWorker: pending gate failed: %s", exc)
        else:
            if screened.passed or screened.failed or screened.expired:
                await self.post_report(
                    subject="proposal_consumer_worker.pending_gate",
                    payload=screened.as_payload(),
                )

        proposals = await self._load_approved_proposals()

        if not proposals:
            await self.post_report(
                subject="proposal_consumer_worker.run.complete",
                payload={"executed": 0, "message": "No approved proposals."},
            )
            logger.info("ProposalConsumerWorker: no approved proposals.")
            return

        logger.info(
            "ProposalConsumerWorker: %d approved proposals to execute.",
            len(proposals),
        )

        from will.autonomy.proposal_executor import ProposalExecutor

        executor = ProposalExecutor(self._ctx)

        succeeded = 0
        failed = 0
        pending = 0
        no_op = 0
        no_op_delegated = 0
        results: list[dict[str, Any]] = []

        try:
            for proposal in proposals:
                proposal_id = proposal["proposal_id"]
                goal = proposal["goal"]

                # A test CORE writes can take minutes. What came to wait for
                # or from the governor meanwhile goes first (#1609).
                if results and not proposal.get("by_governor"):
                    done = {r["proposal_id"] for r in results}
                    if await self._governor_work_waits(done):
                        logger.info(
                            "ProposalConsumerWorker: the governor's proposals go "
                            "first; the rest of this batch waits."
                        )
                        break

                logger.info(
                    "ProposalConsumerWorker: executing proposal '%s' — %s",
                    proposal_id,
                    goal[:80],
                )

                try:
                    result = await executor.execute(
                        proposal_id, self.worker_uuid, write=True
                    )

                    # ADR-101 D4: ProposalExecutor no longer yields pre-claim
                    # on scope collision; result.get("yielded") is dead code.
                    # Content scope is enforced in commit_proposal_changes via
                    # the action's production set rather than path-shaped guards.

                    # #812: gate on lifecycle_status, not the bare `ok` flag.
                    # `ok` historically meant "no action/commit failure", which
                    # stayed True even when the proposal was left FINALIZING
                    # (commit succeeded but the consequence chain never became
                    # durable) — so this worker counted it as succeeded and
                    # ran success effects (test-coverage findings, forwarded
                    # action findings) for a proposal that never reached the
                    # ADR-148 proof state COMPLETED.
                    lifecycle_status = result.get("lifecycle_status")
                    if lifecycle_status == "completed":
                        succeeded += 1
                        logger.info(
                            "ProposalConsumerWorker: proposal '%s' succeeded "
                            "(%d actions, %.2fs)",
                            proposal_id,
                            result["actions_executed"],
                            result["duration_sec"],
                        )
                        # ADR-104 D9 (#901): a NOTHING_TO_COMMIT completion
                        # remediated nothing — the executor revived its
                        # deferred findings on the capped path instead of
                        # resolving them; this Worker posts that record
                        # (cap observations, revival report) so the no-op
                        # is named on the board, never a silent "success".
                        findings_revival = result.get("findings_revival")
                        if findings_revival:
                            no_op += 1
                            no_op_delegated += findings_revival.get(
                                "delegated_count", 0
                            )
                            logger.warning(
                                "ProposalConsumerWorker: proposal '%s' completed "
                                "with nothing to commit — %d deferred finding(s) "
                                "revived, %d delegated to the governor at the "
                                "remediation cap (ADR-104 D10)",
                                proposal_id,
                                findings_revival.get("revived_count", 0),
                                findings_revival.get("delegated_count", 0),
                            )
                            await report_revival(
                                self,
                                proposal_id,
                                findings_revival,
                                report_subject_family="proposal.noop.revival",
                            )
                        await apply_success_effects(self, proposal_id, result)
                    elif lifecycle_status == "finalizing":
                        # Committed but not yet durable — neither success nor
                        # failure. The ADR-148 D4 stuck-finalizing reaper
                        # (ProposalPipelineShopManager) owns re-driving this;
                        # revive_and_report is NOT called here since the
                        # deferred findings are not actually failed, just not
                        # yet resolved, and reviving them would race the
                        # reaper's own ownership of the row.
                        pending += 1
                        logger.warning(
                            "ProposalConsumerWorker: proposal '%s' left "
                            "FINALIZING — commit succeeded but evidence is "
                            "not yet durable; the stuck-finalizing reaper "
                            "will re-drive it (ADR-148 D4).",
                            proposal_id,
                        )
                    else:
                        failed += 1
                        logger.warning(
                            "ProposalConsumerWorker: proposal '%s' failed — %s",
                            proposal_id,
                            result.get("error", "unknown"),
                        )
                        # §7a orchestration: mark_failed has already run inside
                        # executor.execute() and transitioned the proposal row.
                        # Revival + revival report posted via the collaborator
                        # (UPDATE-only service call + Worker-attributed post per
                        # ADR-011).
                        reason = (
                            result.get("failure_reason") or "proposal execution failed"
                        )
                        await revive_and_report(self, proposal_id, reason)

                    # ADR-046 D3b: surface optional flow-step failures (e.g.
                    # silent fix.format failures inside flow.build_tests) in
                    # the run.complete report so they are discoverable without
                    # introducing a new finding subject family.
                    flow_step_failures = summarize_flow_step_failures(
                        result.get("action_results")
                    )
                    results.append(
                        {
                            "proposal_id": proposal_id,
                            "goal": goal,
                            "ok": result["ok"],
                            "lifecycle_status": lifecycle_status,
                            "actions_executed": result.get("actions_executed", 0),
                            "actions_succeeded": result.get("actions_succeeded", 0),
                            "actions_failed": result.get("actions_failed", 0),
                            "duration_sec": result.get("duration_sec", 0),
                            "commit_outcome": result.get("commit_outcome"),
                            "findings_revived": (
                                (result.get("findings_revival") or {}).get(
                                    "revived_count", 0
                                )
                            ),
                            "findings_delegated": (
                                (result.get("findings_revival") or {}).get(
                                    "delegated_count", 0
                                )
                            ),
                            "error": result.get("error"),
                            "flow_step_failures": flow_step_failures,
                        }
                    )

                except GovernanceInstrumentError as e:
                    # Blocked, not failed (ADR-023 D4; ADR-132 D10 · D2 repo
                    # lock): the executor refused before claiming, so the
                    # proposal stays APPROVED and is retried next cycle.
                    pending += 1
                    logger.warning(
                        "ProposalConsumerWorker: proposal '%s' blocked, left "
                        "approved for the next cycle: %s",
                        proposal_id,
                        e,
                    )
                    results.append(
                        {
                            "proposal_id": proposal_id,
                            "goal": goal,
                            "ok": False,
                            "lifecycle_status": "blocked",
                            "error": str(e),
                        }
                    )
                    if e.instrument == SPEND_CAP_INSTRUMENT:
                        await _post_spend_cap_reached(self, e.reason)

                except Exception as e:
                    failed += 1
                    logger.error(
                        "ProposalConsumerWorker: exception executing '%s': %s",
                        proposal_id,
                        e,
                        exc_info=True,
                    )
                    # The executor raised before its internal mark_failed could
                    # run, so we transition the row ourselves and then run the
                    # same revival sequence as the ok=False branch.
                    await mark_proposal_failed(proposal_id, str(e))
                    await revive_and_report(self, proposal_id, str(e))

                    results.append(
                        {
                            "proposal_id": proposal_id,
                            "goal": goal,
                            "ok": False,
                            "lifecycle_status": "failed",
                            "error": str(e),
                        }
                    )

        finally:
            # Release any proposals still in EXECUTING status owned by this
            # worker. Handles graceful-shutdown paths (SIGTERM → CancelledError,
            # unhandled BaseException) that bypass the per-proposal except block.
            released = await release_executing_proposals(self, self.worker_uuid)
            if released:
                logger.warning(
                    "ProposalConsumerWorker: released %d stuck proposal(s) on shutdown",
                    released,
                )

        await self.post_report(
            subject="proposal_consumer_worker.run.complete",
            payload={
                "executed": len(results),
                "succeeded": succeeded,
                "no_op": no_op,
                "no_op_delegated": no_op_delegated,
                "failed": failed,
                "pending": pending,
                "results": results,
                "message": (
                    f"{succeeded} proposals executed ({no_op} with nothing to "
                    f"commit), {failed} failed, {pending} left finalizing "
                    "(ADR-148 D4 reaper owns them)."
                ),
            },
        )

        logger.info(
            "ProposalConsumerWorker: %d succeeded (%d no-op), %d failed, "
            "%d finalizing.",
            succeeded,
            no_op,
            failed,
            pending,
        )

    # -------------------------------------------------------------------------
    # Internal
    # -------------------------------------------------------------------------

    async def _sync_upstream(self) -> None:
        """ADR-132 D10 · D2: fast-forward CORE's clone before executing
        (will.autonomy.proposal_consumer_upkeep.sync_upstream)."""
        await sync_upstream(self, self._ctx)

    async def _deliver_tests(self) -> None:
        """Deliver CORE's generated tests as a pull request; never raises
        (will.autonomy.proposal_consumer_upkeep.deliver_tests)."""
        await deliver_tests(self, self._ctx)

    async def _load_approved_proposals(self) -> list[dict[str, Any]]:
        """
        Load up to _CFG.claim_limit approved proposals, the governor's first
        and the oldest first (ProposalRepository.execution_queue).
        Returns minimal dicts: proposal_id, goal, by_governor.

        Test-generation proposals that cannot run now are left out: the daily
        money cap is reached (ADR-172), no model is configured (#1633), or the
        AI cannot be asked (#1720).
        They stay approved, and as the oldest they would otherwise keep all
        other automatic work from running.
        """
        from body.services.service_registry import service_registry
        from will.autonomy.proposal_repository import ProposalRepository

        paused = None
        try:
            async with service_registry.session() as session:
                repo = ProposalRepository(session)
                proposals = await repo.execution_queue(_CFG.claim_limit)
                tests = [p for p in proposals if is_test_generation(p.actions)]
                if tests:
                    try:
                        await refuse_when_no_model(session, tests[0].actions)
                        await refuse_when_daily_spend_cap_reached(
                            session, tests[0].actions
                        )
                        await _close_spend_cap_alarms()
                        await refuse_when_ai_cannot_be_asked(
                            self._ctx, tests[0].actions
                        )
                    except GovernanceInstrumentError as exc:
                        paused = exc
                        proposals = await repo.execution_queue(
                            _CFG.claim_limit, without_flow=TEST_GEN_FLOW
                        )
        except Exception as e:
            logger.error(
                "ProposalConsumerWorker: failed to load approved proposals: %s", e
            )
            return []
        if paused and paused.instrument == PROMPT_INSTRUMENT:
            logger.warning("ProposalConsumerWorker: tests wait: %s", paused)
        if paused and paused.instrument == SPEND_CAP_INSTRUMENT:
            await _post_spend_cap_reached(self, paused.reason)
        return [
            {
                "proposal_id": p.proposal_id,
                "goal": p.goal,
                "by_governor": p.approval_authority == GOVERNOR,
            }
            for p in proposals
        ]

    async def _governor_work_waits(self, done: set[str]) -> bool:
        """True when a proposal the governor approved is not in ``done``, or a
        new one still needs the run that makes it approvable."""
        from body.services.service_registry import service_registry
        from will.autonomy.pending_proposal_gate import PRE_APPROVAL_CHECK
        from will.autonomy.proposal import ProposalStatus
        from will.autonomy.proposal_repository import ProposalRepository

        try:
            async with service_registry.session() as session:
                repo = ProposalRepository(session)
                approved = await repo.execution_queue(_CFG.claim_limit)
                pending = await repo.list_by_status(ProposalStatus.PENDING)
        except Exception as e:
            logger.warning(
                "ProposalConsumerWorker: could not look for the governor's work: %s", e
            )
            return False
        return any(
            p.approval_authority == GOVERNOR
            and p.proposal_id not in done
            and not is_test_generation(p.actions)  # may be waiting for a model
            for p in approved
        ) or any(
            p.approval_required
            and (p.validation_results or {}).get(PRE_APPROVAL_CHECK) is not True
            for p in pending
        )


async def _close_spend_cap_alarms() -> None:
    """The cap lets test generation through again: earlier alarms are over."""
    from body.services.service_registry import service_registry

    try:
        blackboard = await service_registry.get_blackboard_service()
        alarms = await blackboard.fetch_open_findings(
            prefix=f"{_SPEND_CAP_ALARM}::%", limit=_ALARM_LIMIT
        )
    except Exception as exc:
        logger.warning("ProposalConsumerWorker: spend-cap alarms not read: %s", exc)
        return
    for subject in {alarm["subject"] for alarm in alarms}:
        await close_alarm(
            subject,
            reason="the daily spend cap lets test generation run again",
            resolved_by="proposal_consumer_worker",
            evidence={"allowed_at": datetime.now(UTC).isoformat()},
        )


async def _post_spend_cap_reached(worker: Any, reason: str) -> None:
    """One open finding per UTC day the cap stops test generation (ADR-172);
    later posts that day upsert the same subject."""
    day = datetime.now(UTC).date().isoformat()
    try:
        await worker.post_finding(
            subject=f"{_SPEND_CAP_ALARM}::{day}",
            payload={"day": day, "reason": reason},
            resolution_mechanism="human",
        )
    except Exception as exc:
        logger.warning("ProposalConsumerWorker: spend-cap finding not posted: %s", exc)
