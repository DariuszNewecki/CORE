# src/will/remediation/ceremony.py
"""
RemediationCeremony — the extracted LLM/Crate/Canary/commit ceremony,
originally ViolationRemediator's own process_file/_plan_file/_execute_file.

ADR-153. Extracted so ViolationExecutorWorker (and CLI file-mode) no
longer need to import and instantiate ViolationRemediator — a Worker
subclass — to run this ceremony, which is exactly the constitutional
violation architecture.workers.no_direct_worker_import exists to prevent.

The ceremony was already a self-contained, parameterized, claim-
independent unit before this extraction — its own docstring called
process_file "the Will -> Body delegation interface for file remediation,"
called after the caller has already claimed findings and performed the
RemediationMap gate check. This class makes that independence structural:
it takes a RemediationBlackboard (ADR-153 D2) instead of being a Worker
itself, so posting/marking is attributed to whichever real identity the
caller supplies — never borrowed via a caller_uuid substitution.

ADR-154 D4: the ceremony is now candidate-only. It never applies a fix to
live src/ and never commits — the direct apply/commit terminus (formerly
gated by a `write` flag) has been structurally removed, not merely
disabled. A canonical worker-backed ceremony (real blackboard worker
identity) ends in an automatic human-gated PENDING proposal once
Canary and assisted.validate_diff both pass (ADR-154 D3/D5). CLI
file-mode (no real worker identity) ends in candidate-export-only
(ADR-154 D3a) — a validated candidate is built and logged for
inspection, never submitted as a proposal. Production mutation happens
only after proposal approval, through ProposalExecutor/SandboxLifecycle —
never through this ceremony.

Phase discipline (unchanged from the original):
  RUNTIME phase  — _plan_file():  read source, build architectural context,
                                  validate confidence, decide whether to proceed.
  EXECUTION phase — _execute_file(): AI attempts (Crate, Canary, validate),
                                     candidate construction, proposal/export.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from body.services.proposal_submission_service import (
    ProposalSubmissionError,
    submit_ceremony_proposal,
)
from body.services.validated_candidate_service import build_validated_candidate
from body.validators.code_loss import loss_limits
from shared.infrastructure.database.models.autonomous_proposals import (
    AutonomousProposal,
)
from shared.infrastructure.intent.intent_repository import get_intent_repository
from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.models.validated_remediation_candidate import CandidateConstructionError
from will.agents.prompt_model_iterative_agent import (
    GenerationFailedError,
    PromptModelIterativeAgent,
)
from will.autonomy.proposal_factory import build_assisted_lane_proposal
from will.autonomy.proposal_mapper import ProposalMapper
from will.self_healing.remediation_interpretation.service import (
    RemediationInterpretationError,
    RemediationInterpretationService,
)

from .acceptance import RepairAcceptanceCondition
from .blackboard import RemediationBlackboard
from .context import ContextMixin
from .crate_canary import CrateCanaryMixin
from .llm import PROMPT_NAME, build_prompt_context, parse_repair_reply
from .models import _RemediationPlan


logger = getLogger(__name__)

CORE_ROLE = "algorithm"  # ADR-095 D3

_DRY_RUN_SUBJECT = "audit.remediation.dry_run"
_COMPLETE_SUBJECT = "audit.remediation.complete"
_DRAFT_SUBJECT = "audit.remediation.draft_created"

_CFG = load_operational_config().workers.violation_remediator

_NO_LIMITS = (
    "The law does not say how much code a repair may remove: set "
    "repair_loss.max_share_removed (a share from 0 to 1) and "
    "repair_loss.max_statements_removed in "
    ".intent/enforcement/config/operational_config.yaml. No repair without them."
)


def _rule_statement(rule_id: str | None) -> str:
    """What the law says, so that the AI need not guess it from a rule id."""
    try:
        content = get_intent_repository().get_rule(str(rule_id)).content
        statement = content.get("statement")
    except Exception as exc:
        logger.warning(
            "RemediationCeremony: no statement of rule %s - %s", rule_id, exc
        )
        statement = None
    return str(statement or "(not found in the law)")


# ID: 295e67f1-bffc-4925-8d1c-161e0337d591
class RemediationCeremony(CrateCanaryMixin, ContextMixin):
    """
    The full per-file remediation ceremony: build architectural context,
    invoke RemoteCoder (Grok) via PromptModel to produce a fix, then run
    the Crate/Canary ceremony and validate the resulting diff.

    Candidate-only (ADR-154 D4): this ceremony never applies a fix to live
    src/ and never commits. A canonical worker-backed ceremony (real
    blackboard worker identity) that passes Canary and
    assisted.validate_diff creates an automatic human-gated PENDING proposal
    (ADR-154 D3/D5). CLI file-mode (no real worker identity) stays
    candidate-export-only (ADR-154 D3a) — the validated candidate is built
    and logged for inspection, never submitted as a proposal. Production
    mutation happens only after proposal approval, through
    ProposalExecutor/SandboxLifecycle.

    One Crate per file - all violations in a file are fixed in a single
    LLM invocation to preserve coherence and minimise API cost. A refused fix
    is sent back with the reason, within the code_modification budget (#1684).

    Args:
        core_context: Initialized CoreContext.
        target_rule: Only process findings for this rule ID.
        blackboard: Where to post and mark outcomes (ADR-153 D2) — the
            caller's own identity (WorkerRemediationBlackboard) or a
            declared no-op (NullRemediationBlackboard).
    """

    def __init__(
        self,
        core_context: Any,
        target_rule: str | None,
        blackboard: RemediationBlackboard,
    ) -> None:
        self._ctx = core_context
        self._target_rule = target_rule
        self._blackboard = blackboard
        self._interpretation_service = RemediationInterpretationService()

    # -------------------------------------------------------------------------
    # Top-level per-file orchestration
    # -------------------------------------------------------------------------

    # ID: 4ba0914a-f544-4f55-af37-13097abd0ec8
    async def process_file(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
    ) -> bool:
        """
        Public entry point for per-file ceremony.

        Called by the caller (ViolationExecutorWorker, or
        ViolationRemediator's own run() loop) after it has already
        claimed findings and, where applicable, performed the
        RemediationMap gate check.
        """
        return await self._process_file(file_path, findings)

    async def _process_file(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
    ) -> bool:
        """
        Orchestrate the two-phase ceremony for a single file.

        RUNTIME phase:  _plan_file()    — read, interpret, gate confidence
        EXECUTION phase: _execute_file() — LLM, crate, canary, validate,
                          candidate construction, proposal/export
        """
        plan = await self._plan_file(file_path, findings)
        if plan is None:
            return False

        return await self._execute_file(file_path, findings, plan)

    # -------------------------------------------------------------------------
    # RUNTIME phase — planning
    # -------------------------------------------------------------------------

    async def _plan_file(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
    ) -> _RemediationPlan | None:
        """
        RUNTIME phase: read the source file and build the architectural
        context package.

        Returns None (and marks findings indeterminate) if:
        - the source file cannot be read
        - the architectural context service raises

        This method intentionally performs NO execution-phase actions.
        """
        repo_root = self._ctx.git_service.repo_path
        abs_path = repo_root / file_path

        try:
            original_source = abs_path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning(
                "RemediationCeremony: cannot read %s - %s",
                file_path,
                exc,
            )
            await self._blackboard.mark_findings(findings, "abandoned")
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                f"Cannot read file: {exc}",
            )
            return None

        try:
            baseline_sha = self._ctx.git_service.get_current_commit()
        except RuntimeError as exc:
            logger.warning(
                "RemediationCeremony: git checkpoint failed - %s",
                exc,
            )
            baseline_sha = "unknown"

        try:
            architectural_context = (
                self._interpretation_service.build_reasoning_brief_dict(
                    file_path=file_path,
                    source_code=original_source,
                    findings=findings,
                )
            )
        except RemediationInterpretationError as exc:
            logger.warning(
                "RemediationCeremony: architectural context failed for %s - %s "
                "[indeterminate — halting]",
                file_path,
                exc,
            )
            await self._blackboard.mark_findings(findings, "indeterminate")
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                f"Architectural context indeterminate: {exc}",
            )
            return None

        role_confidence = (
            architectural_context.get("file_role", {}).get("confidence", 0.0) or 0.0
        )

        logger.info(
            "RemediationCeremony: plan ready for %s "
            "(role=%s, confidence=%.2f, recommended=%s)",
            file_path,
            architectural_context.get("file_role", {}).get("role_id", "unknown"),
            role_confidence,
            (architectural_context.get("recommended_strategy") or {}).get(
                "strategy_id", "none"
            ),
        )

        violations_summary = self._build_violations_summary(findings)
        context_text = await self._build_context(file_path, original_source, findings)

        return _RemediationPlan(
            file_path=file_path,
            original_source=original_source,
            baseline_sha=baseline_sha,
            violations_summary=violations_summary,
            architectural_context=architectural_context,
            context_text=context_text,
        )

    def _collect_rule_ids(self, findings: list[dict[str, Any]]) -> list[str] | None:
        """Deduplicated, stably sorted rule ids from *findings*' payloads.

        Returns None if any finding has no resolvable rule id. Such a
        finding must never contribute a fabricated ``"unknown"`` entry to
        the set validated by ``assisted.validate_diff`` — that fallback is
        safe only when building a human-readable label (as
        ``ViolationExecutorWorker._process_file`` and file-mode's
        ``remediate.py`` already do for logging/commit-message purposes),
        never as a member of the actual validated rule set (ADR-154 D1).
        """
        rule_ids: set[str] = set()
        for finding in findings:
            rule = (finding.get("payload") or {}).get("rule")
            if not rule:
                return None
            rule_ids.add(str(rule))
        return sorted(rule_ids)

    def _build_violations_summary(self, findings: list[dict[str, Any]]) -> str:
        """Produce a JSON summary of violations for the LLM prompt."""
        violations = []
        for finding in findings:
            payload = finding.get("payload") or {}
            rule_id = payload.get("rule", self._target_rule)
            violations.append(
                {
                    "rule": rule_id,
                    "rule_statement": _rule_statement(rule_id),
                    "file_path": payload.get("file_path"),
                    "line_number": payload.get("line_number"),
                    "message": payload.get("message", ""),
                    "severity": payload.get("severity", "warning"),
                }
            )
        return json.dumps(violations, indent=2)

    def _check_atomic_action_coverage(
        self, findings: list[dict[str, Any]]
    ) -> str | None:
        """Check if all finding rules map to an ACTIVE atomic action.

        Returns the action_id if every rule in *findings* maps to the same
        ACTIVE action. Returns None otherwise (mixed actions or unmapped
        rules). The confidence floor is applied by _load_remediation_map from
        governance_paths.yaml (autonomy.remediation.min_confidence_floor,
        #964): a below-floor ACTIVE entry is never in the map.
        """
        from body.autonomy.audit_analyzer import _load_remediation_map
        from shared.path_resolver import PathResolver

        try:
            path_resolver = PathResolver(self._ctx.git_service.repo_path)
            remediation_map = _load_remediation_map(path_resolver)
        except Exception:
            return None

        if not remediation_map:
            return None

        mapped_actions: set[str] = set()
        for finding in findings:
            payload = finding.get("payload") or {}
            rule = payload.get("rule") or payload.get("check_id") or ""
            entry = remediation_map.get(rule)
            if entry and entry.get("status") == "ACTIVE":
                mapped_actions.add(entry["action"])
            else:
                return None

        # Only defer if all findings map to a single atomic action.
        if len(mapped_actions) == 1:
            return mapped_actions.pop()
        return None

    # -------------------------------------------------------------------------
    # EXECUTION phase — ceremony
    # -------------------------------------------------------------------------

    async def _execute_file(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
        plan: _RemediationPlan,
    ) -> bool:
        """
        EXECUTION phase: LLM proposal, Crate, Canary, patch validation,
        candidate construction, proposal/export.

        plan.architectural_context is passed to the LLM as advisory
        evidence, labelled explicitly as 'architectural_context' — not as
        a planning directive. The LLM's obligation is to satisfy the rule,
        not to follow the brief.
        """
        # Gate: if all finding rules have a mapped atomic action in the
        # remediation map, this ceremony must not handle them — they
        # belong to the constitutional path (RemediatorWorker). Release
        # the claims back to open so RemediatorWorker can pick them up.
        mapped_action = self._check_atomic_action_coverage(findings)
        if mapped_action is not None:
            logger.info(
                "RemediationCeremony: all rules for %s are covered by atomic "
                "action '%s' — releasing findings to open for RemediatorWorker",
                file_path,
                mapped_action,
            )
            # #899: only this worker's claims; CLI file-mode (no worker)
            # claimed nothing, so there is nothing to release.
            worker_uuid = self._blackboard.worker_uuid
            if worker_uuid is not None:
                bb = await self._ctx.registry.get_blackboard_service()
                finding_ids = [f["id"] for f in findings]
                await bb.release_claimed_entries(finding_ids, claimed_by=worker_uuid)
            return False

        # Two refusals before the first AI call: nothing the AI answers can
        # cure them.
        rule_ids = self._collect_rule_ids(findings)
        if rule_ids is None:
            await self._abandon(
                file_path,
                findings,
                "One or more findings have no resolvable rule id; cannot validate.",
            )
            return False

        limits = loss_limits(load_operational_config().repair_loss)
        if limits is None:
            # Not the findings' fault, so not "abandoned": that counts towards
            # blackboard.remediation_cap_n.
            await self._blackboard.mark_findings(findings, "indeterminate")
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                _NO_LIMITS,
            )
            logger.error("RemediationCeremony: %s", _NO_LIMITS)
            return False

        cognitive_service = self._ctx.cognitive_service
        if cognitive_service is None:
            await self._abandon(file_path, findings, "This process has no AI service.")
            return False

        # ADR-154 D1 / #1684: every check of an attempt sits in the acceptance
        # condition, fail-closed. A refused fix goes back to the AI with the
        # reason, within the code_modification budget; nothing below runs
        # without an accepted attempt.
        acceptance = RepairAcceptanceCondition(self, self._ctx, plan, rule_ids, limits)
        agent = PromptModelIterativeAgent()
        try:
            await agent.generate(
                prompt_name=PROMPT_NAME,
                repair_prompt_name=PROMPT_NAME,
                context=build_prompt_context(plan, self._target_rule),
                target_path=file_path,
                acceptance=acceptance,
                cognitive_service=cognitive_service,
                step_ref=PROMPT_NAME,
                task_type="code_modification",
                reply_parser=parse_repair_reply,
            )
        except GenerationFailedError as exc:
            last_error = "\n".join(exc.violations) or "no check was reached"
            await self._abandon(
                file_path,
                findings,
                f"No fix after {exc.attempts} attempt(s), {exc.reason}: {last_error}",
            )
            return False

        patch = acceptance.patch
        validation_run_id = acceptance.validation_run_id

        # ADR-154 D3/D5: canonical worker/rule-mode findings get an
        # automatic human-gated PENDING proposal here. Once a PENDING proposal is
        # created (or its creation fails), this method returns — a
        # canonical passing ceremony never applies or commits.
        worker_uuid = self._blackboard.worker_uuid
        if worker_uuid is not None:
            return await self._create_ceremony_draft(
                file_path,
                findings,
                plan,
                rule_ids,
                patch,
                validation_run_id,
                worker_uuid,
                agent.refusals,
            )

        # ADR-154 D3a: worker_uuid is None only for CLI file-mode's
        # NullRemediationBlackboard — synthetic, non-canonical findings
        # with no durable blackboard lineage. File-mode is
        # candidate-export-only: it may not create a proposal (D5's
        # eligibility guard already forecloses that).
        return await self._export_candidate_only(
            file_path,
            findings,
            plan,
            rule_ids,
            patch,
            validation_run_id,
            agent.refusals,
        )

    async def _abandon(
        self, file_path: str, findings: list[dict[str, Any]], reason: str
    ) -> None:
        """Give the findings up, once, with the reason on record."""
        logger.warning("RemediationCeremony: %s abandoned - %s", file_path, reason)
        await self._blackboard.mark_findings(findings, "abandoned")
        await self._blackboard.post_failed(
            file_path, findings, self._target_rule, reason
        )

    # -------------------------------------------------------------------------
    # ADR-154 D3 — candidate -> privileged candidate -> human-gated PENDING
    # -------------------------------------------------------------------------

    async def _create_ceremony_draft(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
        plan: _RemediationPlan,
        rule_ids: list[str],
        patch: str,
        validation_run_id: str,
        worker_uuid: uuid.UUID,
        refusals: list[str],
    ) -> bool:
        """Build the privileged candidate and atomically submit the
        ceremony's human-gated PENDING proposal (ADR-154 D3).

        Called only when ``self._blackboard.worker_uuid`` is not None —
        i.e. never for CLI file-mode (ADR-154 D3a stays candidate-export-
        only). ``findings`` are the real canonical blackboard rows this
        ceremony claimed; their ``id``s are the candidate's finding_ids.

        On any failure (candidate construction, or the atomic submission),
        deliberately does NOT touch finding claim/status. The submission
        service's transaction is all-or-nothing — a failed submission
        changes nothing in the database, so the findings remain exactly as
        claimed (normally still owned by this worker). Calling
        ``release_claimed_entries`` here would be unsafe (it checks
        ``status='claimed'`` only, not ownership — CLAUDE.md/#812-adjacent
        concern) and is unnecessary: nothing needs releasing when nothing
        changed. A submission that failed specifically because
        ``claimed_by`` no longer matches this worker means some other
        worker now legitimately owns that row — this method must not mark
        it abandoned or anything else, since it is no longer this
        ceremony's claim to dispose of. Any row that stayed stuck this way
        is within the periodic orphan-claim reaper's existing remit
        (ADR-072), not a new gap this method must plug.
        """
        canonical_finding_ids = [str(f["id"]) for f in findings]

        try:
            candidate = await build_validated_candidate(
                finding_ids=canonical_finding_ids,
                rule_ids=rule_ids,
                patch=patch,
                validation_run_id=validation_run_id,
                subject_files=[file_path],
            )
        except CandidateConstructionError as exc:
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                f"Candidate construction failed: {exc}",
            )
            return False

        proposal = build_assisted_lane_proposal(
            candidate,
            goal=(
                f"Autonomous remediation of {', '.join(rule_ids)} in "
                f"{file_path} via ceremony-authored diff"
            ),
            created_by="remediation-ceremony",
            producer="core:remediation-ceremony",
            extra_constraints={"proposal_origin": "ceremony"},
        )
        proposal_model = ProposalMapper.to_db_model(proposal, AutonomousProposal)

        try:
            proposal_id = await submit_ceremony_proposal(
                proposal_model,
                finding_ids=canonical_finding_ids,
                expected_worker_uuid=worker_uuid,
                expected_rule_ids=rule_ids,
            )
        except ProposalSubmissionError as exc:
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                f"Ceremony proposal submission failed: {exc}",
            )
            return False

        # The atomic submission already transitioned every finding
        # claimed -> deferred_to_proposal in SQL — no mark_findings call
        # here would be correct (the older 'abandoned'/'resolved' terminal
        # statuses do not apply to a deferred finding).
        await self._blackboard.post_report(
            subject=f"{_DRAFT_SUBJECT}::{file_path}",
            payload={
                "file_path": file_path,
                "proposal_id": proposal_id,
                "candidate_id": candidate.candidate_id,
                "rule_ids": rule_ids,
                "finding_ids": canonical_finding_ids,
                "validation_run_id": validation_run_id,
                "production_set": candidate.production_set,
                "baseline_sha": plan.baseline_sha,
                "attempts": len(refusals) + 1,
                "refusals": refusals,
            },
        )
        logger.info(
            "RemediationCeremony: [PENDING] created proposal %s for %s "
            "(%d finding(s), rules=%s)",
            proposal_id,
            file_path,
            len(findings),
            rule_ids,
        )
        return True

    async def _export_candidate_only(
        self,
        file_path: str,
        findings: list[dict[str, Any]],
        plan: _RemediationPlan,
        rule_ids: list[str],
        patch: str,
        validation_run_id: str,
        refusals: list[str],
    ) -> bool:
        """ADR-154 D3a candidate-export-only terminus.

        Called only when ``self._blackboard.worker_uuid`` is None — i.e.
        only for CLI file-mode's ``NullRemediationBlackboard``, whose
        findings are synthetic UUIDs with no durable blackboard lineage.
        Builds the privileged ``ValidatedRemediationCandidate`` purely for
        inspection: never constructs or submits a proposal (the candidate's
        ``finding_ids`` here are file-mode's synthetic UUIDs — diagnostic
        metadata only, never real lineage a submission could defer), and
        never applies or commits (ADR-154 D4: that terminus no longer
        exists anywhere in this ceremony).

        ``NullRemediationBlackboard``'s methods are true no-ops (ADR-153),
        so this posts nothing anywhere. The candidate's fields (patch,
        patch_digest, validated_base_sha, production_set) are still
        constructed and logged for local operator visibility even though
        nothing durable is written.
        """
        try:
            candidate = await build_validated_candidate(
                finding_ids=[str(f["id"]) for f in findings],
                rule_ids=rule_ids,
                patch=patch,
                validation_run_id=validation_run_id,
                subject_files=[file_path],
            )
        except CandidateConstructionError as exc:
            await self._blackboard.post_failed(
                file_path,
                findings,
                self._target_rule,
                f"Candidate construction failed: {exc}",
            )
            return False

        await self._blackboard.post_observation(
            subject=f"{_DRY_RUN_SUBJECT}::{file_path}",
            payload={
                "file_path": file_path,
                "rule": self._target_rule,
                "candidate_id": candidate.candidate_id,
                "patch": candidate.patch,
                "patch_digest": candidate.patch_digest,
                "validated_base_sha": candidate.validated_base_sha,
                "production_set": candidate.production_set,
                "validation_run_id": validation_run_id,
                "rule_ids": rule_ids,
                "violations_count": len(findings),
                "attempts": len(refusals) + 1,
                "refusals": refusals,
                "architectural_context": plan.architectural_context,
                "message": (
                    "Candidate-export-only (ADR-154 D3a): CLI file-mode "
                    "findings are synthetic and have no canonical "
                    "blackboard lineage, so this candidate cannot back a "
                    "proposal. Nothing was written or committed. Submit "
                    "through a canonical worker/rule-mode ceremony, or the "
                    "assisted lane, if this fix should be applied."
                ),
            },
            status="dry_run_complete",
        )
        await self._blackboard.mark_findings(findings, "abandoned")
        logger.info(
            "RemediationCeremony: [CANDIDATE-EXPORT] %s - assisted.validate_diff "
            "passed on attempt %d, candidate %s ready for inspection (no proposal, "
            "no write, no commit).",
            file_path,
            len(refusals) + 1,
            candidate.candidate_id,
        )
        return True
