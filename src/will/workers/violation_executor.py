# src/will/workers/violation_executor.py
"""
ViolationExecutorWorker - Discovery path for unmapped rules.

Will-layer acting worker. Claims open audit violation findings whose rules
have no active RemediationMap entry, runs the LLM remediation ceremony via
will.remediation.RemediationCeremony, and surfaces AtomicAction candidates
to the Blackboard after each successful fix.

ADR-153: this worker used to import and instantiate ViolationRemediator
(a Worker subclass in will.workers.violation_remediator_body) directly —
the exact worker-to-worker composition architecture.workers.no_direct_worker_import
forbids. The ceremony ViolationRemediator ran is now RemediationCeremony,
a non-Worker service; this worker posts/marks through its own identity via
WorkerRemediationBlackboard, with no caller_uuid substitution.

Constitutional role in the remediation system:

    RemediatorWorker (Will)     — Handles MAPPED rules → Proposals
    ViolationExecutorWorker     — Handles UNMAPPED rules → Candidates   ← THIS
    RemediationCeremony         — Performs the ceremony for both this
                                   worker and ViolationRemediator's own
                                   autonomous path (ADR-153)

RemediatorWorker has priority. It runs first and claims findings whose rules
are mapped. ViolationExecutorWorker claims only what remains — findings whose
rules have no active RemediationMap entry (confidence >= 0.80).

The primary output is not a fixed file. It is an AtomicAction candidate —
evidence that a particular LLM-reasoned fix worked for a particular rule,
surfaced on the Blackboard for human review and eventual codification.

When a rule is codified into an AtomicAction and added to the RemediationMap,
it graduates to RemediatorWorker and ViolationExecutorWorker never touches it
again. Reducing this worker's workload to zero means CORE has fully codified
its remediation knowledge.

See: .specs/papers/CORE-ViolationExecutor.md
     .specs/papers/CORE-OptimizerWorker.md

Constitutional standing:
- Declaration:      .intent/workers/violation_executor.yaml
- Class:            acting
- Phase:            execution
- Permitted tools:  llm.remote_coder, file.read, crate.create,
                    canary.validate
- Approval:         true (inherited from the RemediationCeremony ceremony)

LAYER: will/workers — acting worker. Runs the extracted execution ceremony
via will.remediation.RemediationCeremony.process_file() (ADR-153).

ADR-091 D2 Revision B resolution classification:
- Subject:               coherence.violation_executor.blast_bound (busy signal)
- resolution_mechanism:  self_resolve
- Resolver path:         this worker, via finding_state.close_busy_signal, in
                         a later cycle that saw the whole queue and found it
                         fits under the cap. Never by elapsed time.
- Not eligible for ADR-045 awaiting_reaudit: it observes the live queue;
  there is no artifact to re-evaluate.
"""

from __future__ import annotations

import asyncio
from typing import Any

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.workers.base import Worker


logger = getLogger(__name__)

_CANDIDATE_SUBJECT = "audit.remediation.candidate"
_BLAST_BOUND_SUBJECT = "coherence.violation_executor.blast_bound"
_CFG = load_operational_config().workers.violation_executor

# Bounded sample of deferred-file paths included in the blast-bound
# OPEN-finding payload for operator inspection. Keep small enough to fit
# comfortably in a CLI render and a blackboard JSONB row. Same pattern as
# ADR-070 D8's _REAP_SAMPLE_SIZE in orchestrator.py — payload-shaping
# constant, not a governance bound.
_DEFERRED_PATHS_SAMPLE_SIZE = 20


# ID: ba3704d8-23da-49d2-b67d-7b42f33fce83
class ViolationExecutorWorker(Worker):
    """
    Acting worker. Discovery path for rules with no RemediationMap entry.

    Claims open audit violation findings for unmapped rules, runs the
    full LLM + Crate + Canary ceremony via RemediationCeremony (ADR-153),
    and surfaces AtomicAction candidates on the Blackboard after success.

    Args:
        core_context: Initialized CoreContext.
    """

    declaration_name = "violation_executor"

    def __init__(self, core_context: Any) -> None:
        super().__init__()
        self._ctx = core_context
        # Constitutional blast bound — per-cycle files-rewritten cap.
        # MUST be declared in the worker YAML at
        # `mandate.schedule.files_per_cycle_max`. Missing declaration is a
        # constitutional gap; the worker refuses to load (cognate with
        # ADR-069 D3's no-runtime-fallback rule for lease_seconds). The
        # YAML is the single source of truth — no module-level default.
        try:
            self._files_per_cycle_max: int = int(
                self._declaration["mandate"]["schedule"]["files_per_cycle_max"]
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                "violation_executor.yaml is missing or has an invalid "
                "mandate.schedule.files_per_cycle_max — the per-cycle blast "
                "bound MUST be declared on the worker artifact (no runtime "
                "fallback, cognate with ADR-069 D3 for lease_seconds). "
                f"Underlying error: {type(exc).__name__}: {exc}"
            ) from exc

    # ID: 4cb3dadb-8f63-4da1-8725-c88bcf819d3b
    async def run(self) -> None:
        """
        Main cycle. Steps 1-10 from CORE-ViolationExecutor.md.
        """
        # Lazy import (finding-state helpers, ADR-095 split): keeps
        # will.remediation off this module's import-time graph, as before.
        from will.remediation import finding_state

        # Step 1: Heartbeat
        await self.post_heartbeat()

        logger.info("ViolationExecutorWorker: starting")

        cap_n = load_operational_config().blackboard.remediation_cap_n

        # Step 2: Load RemediationMap — determine which rules are already mapped
        # asyncio.to_thread: _load_remediation_map reads YAML from disk synchronously;
        # without this the event loop blocks for 1-16s per cycle under normal load.
        mapped_rule_ids = await asyncio.to_thread(self._load_mapped_rule_ids)
        logger.info(
            "ViolationExecutorWorker: %d rule(s) mapped in RemediationMap.",
            len(mapped_rule_ids),
        )

        # Steps 1-2 (claim): Claim open findings for unmapped rules only
        findings, whole_queue_seen = await finding_state.claim_unmapped_findings(
            mapped_rule_ids, claimed_by=self._worker_uuid, limit=_CFG.claim_limit
        )

        if not findings:
            if whole_queue_seen:
                await finding_state.close_busy_signal(
                    _BLAST_BOUND_SUBJECT,
                    queued_files=0,
                    cap=self._files_per_cycle_max,
                )
            await self.post_report(
                subject="violation_executor.run.complete",
                payload={
                    "message": "No open unmapped violation findings.",
                    "mapped_rule_count": len(mapped_rule_ids),
                },
            )
            logger.info(
                "ViolationExecutorWorker: no unmapped findings — nothing to do."
            )
            return

        logger.info(
            "ViolationExecutorWorker: claimed %d unmapped finding(s).",
            len(findings),
        )

        # Step 2 (group): Group by file_path
        by_file: dict[str, list[dict[str, Any]]] = {}
        for finding in findings:
            payload = finding.get("payload") or {}
            file_path = str(payload.get("file_path") or "").strip()
            if not file_path:
                logger.warning(
                    "ViolationExecutorWorker: skipping finding %s — missing file_path",
                    finding.get("id"),
                )
                continue
            by_file.setdefault(file_path, []).append(finding)

        logger.info(
            "ViolationExecutorWorker: %d finding(s) across %d file(s).",
            len(findings),
            len(by_file),
        )

        # Blast-bound rail: cap files-per-cycle (2026-05-24 hardening sweep).
        # The work is not lost — deferred files' findings are released back to
        # `open` and re-enter the queue for the next cycle. Pacing, not censor.
        # When the cap is hit, an OPEN coherence finding surfaces it for
        # governor visibility (parallel to ADR-070 D8's writer-as-sensor
        # OPEN-finding pattern when guards trip).
        all_files = list(by_file.items())
        blast_bound_hit = len(all_files) > self._files_per_cycle_max
        deferred_paths: list[str] = []
        if blast_bound_hit:
            deferred = all_files[self._files_per_cycle_max :]
            deferred_findings = [f for _, f_list in deferred for f in f_list]
            deferred_paths = [path for path, _ in deferred]

            await finding_state.release_findings(
                deferred_findings, claimed_by=self._worker_uuid
            )
            await self._post_blast_bound_finding(
                cap=self._files_per_cycle_max,
                total_files=len(all_files),
                deferred_paths=deferred_paths,
            )
            logger.warning(
                "ViolationExecutorWorker: BLAST BOUND reached — processing "
                "%d/%d files; %d finding(s) for %d deferred file(s) released "
                "to open for next cycle.",
                self._files_per_cycle_max,
                len(all_files),
                len(deferred_findings),
                len(deferred_paths),
            )
            by_file = dict(all_files[: self._files_per_cycle_max])
        elif whole_queue_seen:
            await finding_state.close_busy_signal(
                _BLAST_BOUND_SUBJECT,
                queued_files=len(all_files),
                cap=self._files_per_cycle_max,
            )

        succeeded = 0
        failed = 0
        candidates_surfaced = 0
        capped = 0

        # Steps 3-10: Process each file
        for file_path, file_findings in by_file.items():
            # ADR-104 D9 circuit breaker (unmapped-rule path), as amended
            # 2026-10-03: query the accumulated attempt count from prior
            # abandoned findings. At or over cap_n, delegate the fresh findings
            # to the governor once rather than running a ceremony that will
            # fail again — never abandon, which would re-post them every cycle.
            inherited = await finding_state.query_file_attempt_count(file_path)
            if inherited >= cap_n:
                entry_ids = [str(f["id"]) for f in file_findings]
                await finding_state.delegate_capped_findings(
                    entry_ids, inherited, file_path
                )
                capped += 1
                logger.warning(
                    "ViolationExecutorWorker: '%s' — remediation cap exhausted "
                    "(inherited=%d, cap=%d); %d finding(s) delegated to the governor",
                    file_path,
                    inherited,
                    cap_n,
                    len(entry_ids),
                )
                continue

            ok, handled_rule_ids = await self._process_file(
                file_path, file_findings, mapped_rule_ids
            )
            if ok:
                succeeded += 1
                # Step 10: Surface candidate for each handled rule
                for rule_id in handled_rule_ids:
                    await self._surface_candidate(rule_id, file_path)
                    candidates_surfaced += 1
            else:
                failed += 1

        await self.post_report(
            subject="violation_executor.run.complete",
            payload={
                "claimed": len(findings),
                "files": len(by_file),
                "succeeded": succeeded,
                "failed": failed,
                "capped": capped,
                "candidates_surfaced": candidates_surfaced,
                "blast_bound": {
                    "cap": self._files_per_cycle_max,
                    "hit": blast_bound_hit,
                    "deferred_files": len(deferred_paths),
                },
            },
        )
        logger.info(
            "ViolationExecutorWorker: done — %d succeeded, %d failed, "
            "%d capped, %d candidates.",
            succeeded,
            failed,
            capped,
            candidates_surfaced,
        )

    # -------------------------------------------------------------------------
    # Per-file orchestration
    # -------------------------------------------------------------------------

    # ID: 0cd4ad14-321d-418c-8ac0-9f79d4f8c29a
    async def _process_file(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
        mapped_rule_ids: set[str],
    ) -> tuple[bool, list[str]]:
        """
        Steps 3-9 for a single file.

        Returns (success, list_of_rule_ids_processed).
        """
        # Lazy import (finding-state helpers, ADR-095 split): keeps
        # will.remediation off this module's import-time graph, as before.
        from will.remediation import finding_state

        # Step 4: RemediationMap gate — race condition check.
        # If any finding's rule became mapped AFTER we claimed it,
        # release those findings back to open for RemediatorWorker.
        late_mapped = [
            f
            for f in findings
            if str((f.get("payload") or {}).get("rule") or "") in mapped_rule_ids
        ]
        if late_mapped:
            await finding_state.release_findings(
                late_mapped, claimed_by=self._worker_uuid
            )
            findings = [f for f in findings if f not in late_mapped]
            logger.info(
                "ViolationExecutorWorker: released %d finding(s) back to open "
                "(RemediationMap gate — late-mapped rule).",
                len(late_mapped),
            )

        if not findings:
            # All findings for this file were late-mapped and released.
            return False, []

        # Collect rule IDs from this file's findings (for candidate surfacing)
        rule_ids = sorted(
            {str((f.get("payload") or {}).get("rule") or "unknown") for f in findings}
        )

        # Steps 5-9: run the extracted ceremony (ADR-153).
        # One LLM invocation covers all violations in this file.
        # target_rule: single rule if one, semicolon-joined if multiple.
        target_rule = rule_ids[0] if len(rule_ids) == 1 else "; ".join(rule_ids)

        try:
            from will.remediation import (
                RemediationCeremony,
                WorkerRemediationBlackboard,
            )

            # Ensure action_executor is available on the context. CoreContext
            # declares the field with a None default, so test for None, not
            # for the attribute: the daemon injects a context whose executor
            # is None, and a hasattr guard never fired there (crate creation
            # then crashed on None.execute — 2026-10-02).
            if getattr(self._ctx, "action_executor", None) is None:
                from body.atomic.executor import ActionExecutor

                self._ctx.action_executor = ActionExecutor(self._ctx)

            # ADR-153: posts/marks land under this worker's own, genuinely
            # registered identity — no caller_uuid substitution.
            blackboard = WorkerRemediationBlackboard(self, self._ctx)
            ceremony = RemediationCeremony(
                core_context=self._ctx,
                target_rule=target_rule,
                blackboard=blackboard,
            )
            ok = await ceremony.process_file(file_path, findings)
            return ok, rule_ids if ok else []

        except Exception as exc:
            logger.error(
                "ViolationExecutorWorker: ceremony failed for '%s' — %s",
                file_path,
                exc,
            )
            await finding_state.abandon_findings(findings)
            return False, []

    # -------------------------------------------------------------------------
    # Step 10: Surface candidate
    # -------------------------------------------------------------------------

    # ID: 14ff66a6-3e70-480b-9a97-d35327621c2f
    async def _surface_candidate(self, rule_id: str, file_path: str) -> None:
        """
        Step 10: Post an AtomicAction candidate to the Blackboard.

        This is the primary discovery output of ViolationExecutorWorker.
        OptimizerWorker (once implemented) will consume these candidates.
        Until then, the human architect monitors them directly.

        Subject: audit.remediation.candidate::{rule_id}
        """
        try:
            await self.post_report(
                subject=f"{_CANDIDATE_SUBJECT}::{rule_id}",
                payload={
                    "rule_id": rule_id,
                    "file_path": file_path,
                    "worker": "violation_executor",
                    "note": (
                        "AtomicAction candidate. A fix for this rule was "
                        "successfully produced by LLM and validated by Canary. "
                        "If this pattern recurs, codify it as an AtomicAction "
                        "and add to RemediationMap to graduate this rule to "
                        "RemediatorWorker. See CORE-ViolationExecutor.md §4."
                    ),
                },
            )
            logger.info(
                "ViolationExecutorWorker: candidate surfaced — rule='%s' file='%s'",
                rule_id,
                file_path,
            )
        except Exception as exc:
            # Candidate surfacing is best-effort — failure does not invalidate the fix.
            logger.warning(
                "ViolationExecutorWorker: candidate surfacing failed for rule '%s': %s",
                rule_id,
                exc,
            )

    # -------------------------------------------------------------------------
    # RemediationMap loader
    # -------------------------------------------------------------------------

    # ID: a533cee7-1062-4ec0-9fd3-693e3152406d
    def _load_mapped_rule_ids(self) -> set[str]:
        """
        Load the set of rule IDs with active RemediationMap entries.

        Delegates to _load_remediation_map() from body.autonomy.audit_analyzer
        via PathResolver — the same pattern used by ViolationRemediatorWorker.
        Never hardcodes paths or structure.

        Returns empty set on any load error (safe fallback: treat all rules
        as unmapped and claim all violation findings).
        """
        try:
            from body.autonomy.audit_analyzer import _load_remediation_map
            from shared.path_resolver import PathResolver

            path_resolver = PathResolver(self._ctx.git_service.repo_path)
            remediation_map = _load_remediation_map(path_resolver)
            return set(remediation_map.keys())
        except Exception as exc:
            logger.warning(
                "ViolationExecutorWorker: could not load RemediationMap (%s). "
                "Proceeding with empty mapped set — all violation findings eligible.",
                exc,
            )
            return set()

    # -------------------------------------------------------------------------
    # Blackboard helpers
    # -------------------------------------------------------------------------

    # ID: 7e1d8f4a-3c2b-4d5e-9a6f-2c4d8b3e9f1c
    async def _post_blast_bound_finding(
        self,
        *,
        cap: int,
        total_files: int,
        deferred_paths: list[str],
    ) -> None:
        """
        Post an OPEN finding when the per-cycle blast bound is reached.

        Mirrors the ADR-070 D8 writer-as-sensor OPEN-finding pattern: the
        system noticed the rate-limit and surfaces it for governor visibility.
        Not autonomously remediated — operator may choose to increase the
        cap (amend the YAML), investigate why so many files are queued, or
        accept the pacing.

        One open row at most: the publisher's upsert counts a repeat on the
        row that is already open. A later cycle closes it (close_busy_signal).

        Bounded sample of deferred paths included in the payload (max 20)
        so the finding fits comfortably in a CLI render and a blackboard
        JSONB row.
        """
        try:
            await self.post_finding(
                subject=_BLAST_BOUND_SUBJECT,
                payload={
                    "rule_id": _BLAST_BOUND_SUBJECT,
                    "severity": "medium",
                    "drift_class": "per_cycle_cap_reached",
                    "cap": cap,
                    "total_files_queued": total_files,
                    "deferred_files_count": len(deferred_paths),
                    "deferred_paths_sample": deferred_paths[
                        :_DEFERRED_PATHS_SAMPLE_SIZE
                    ],
                    "remediation": "deferred-to-next-cycle",
                    "remediation_hint": (
                        f"{total_files} files were queued in this cycle, "
                        f"above the declared cap of {cap}. "
                        f"{len(deferred_paths)} file(s) deferred to the next "
                        f"cycle. If the queue consistently exceeds the cap, "
                        f"investigate upstream (is a sensor over-emitting?) "
                        f"or amend the cap in violation_executor.yaml."
                    ),
                    "pair_id": "violation_executor ↔ src/",
                },
                resolution_mechanism="self_resolve",
            )
        except Exception as exc:
            logger.warning(
                "ViolationExecutorWorker: blast-bound finding post failed: %s",
                exc,
            )
