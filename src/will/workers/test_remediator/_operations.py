# src/will/workers/test_remediator/_operations.py
"""
Module-level operations for TestRemediatorWorker.

Extracted from the monolithic worker file to satisfy modularity.needs_split.
All functions are private (`_name`) — they are consumed exclusively by
TestRemediatorWorker.run().
"""

from __future__ import annotations

import uuid
from typing import Any

from shared.logger import getLogger
from will.autonomy.proposal import (
    Proposal,
    ProposalAction,
    ProposalProvenance,
    ProposalScope,
    ProposalStatus,
)
from will.autonomy.safe_auto_approval_envelope import SafeAutoApprovalDeniedError


logger = getLogger(__name__)

# ADR-133 D3/D4: symbol-granular flow; file-level flow.build_tests removed.
_TARGET_FLOW_ID_SYMBOL = "flow.build_test_for_symbol"
# ADR-091 D2: rule names track the canonical sub_namespaces emitted by
# TestRunnerSensor (`python::test.runner.missing` and `python::test.runner.failure`).
# Used in proposal goal text and constitutional_constraints.rules for audit
# trail honesty — not for finding lookup (that uses the predicate below).
_TARGET_RULES: list[str] = ["test.runner.missing", "test.runner.failure"]

_ACTIVE_STATUSES: frozenset[ProposalStatus] = frozenset(
    {
        ProposalStatus.PENDING,
        ProposalStatus.APPROVED,
        ProposalStatus.EXECUTING,
    }
)


async def _load_open_findings(worker_uuid: uuid.UUID) -> list[dict[str, Any]]:
    """
    Claim open `python::test.runner.missing` and `python::test.runner.failure`
    findings from the Blackboard (ADR-091 D2 canonical subject format).

    Single claim_findings_by_patterns call backed by the test-remediation
    predicate (`shared.infrastructure.intent.test_namespaces`) — derived
    from `TestRunnerSensor`'s declared `mandate.scope.rule_namespace` value
    (`test.runner`) plus its D2-permitted dotted extensions. TestCoverageSensor
    is intentionally outside this set: its `python::test.coverage::*` output
    is consumed by TestRunnerSensor as work-to-do, not by TestRemediator.

    Findings without a source_file in payload are released immediately so
    they do not stay claimed indefinitely.
    """
    from body.services.service_registry import service_registry
    from shared.infrastructure.intent.test_namespaces import (
        test_remediation_like_patterns,
    )

    try:
        blackboard_service = await service_registry.get_blackboard_service()
        merged = await blackboard_service.claim_findings_by_patterns(
            patterns=test_remediation_like_patterns(),
            limit=200,
            claimed_by=worker_uuid,
        )
    except Exception as e:
        logger.error("TestRemediatorWorker: failed to load findings: %s", e)
        return []

    if not merged:
        return []

    valid: list[dict[str, Any]] = []
    invalid_ids: list[str] = []
    for finding in merged:
        payload = finding.get("payload") or {}
        if payload.get("source_file"):
            valid.append(finding)
        else:
            invalid_ids.append(finding["id"])

    if invalid_ids:
        try:
            blackboard_service = await service_registry.get_blackboard_service()
            released = await blackboard_service.release_claimed_entries(
                invalid_ids, claimed_by=worker_uuid
            )
            logger.info(
                "TestRemediatorWorker: released %d/%d findings missing "
                "source_file at claim time",
                released,
                len(invalid_ids),
            )
        except Exception as e:
            logger.error(
                "TestRemediatorWorker: failed to release invalid "
                "findings at claim time: %s",
                e,
            )

    return valid


async def _query_source_file_attempt_count(source_file: str) -> int:
    """
    Return the highest remediation_attempt_count from abandoned findings for
    this source_file so new findings can inherit it (ADR-104 D9).

    When sensors post fresh findings after a prior cycle exhausted the
    remediation cap and abandoned findings, the new findings start at count=0.
    This query provides the inherited ceiling so the new cycle continues from
    where the last one ended, preventing the cap from being bypassed via
    finding renewal.  Returns 0 on error or when no abandoned findings exist.
    """
    from body.services.service_registry import service_registry

    try:
        bb_service = await service_registry.get_blackboard_service()
        return await bb_service.query_max_remediation_attempt_count(source_file)
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: could not query inherited attempt count "
            "for '%s': %s — defaulting to 0",
            source_file,
            e,
        )
        return 0


async def _inherit_attempt_count(entry_ids: list[str], count: int) -> None:
    """
    Set remediation_attempt_count = GREATEST(existing, count) on each entry.

    Called after _create_proposal so freshly-posted
    findings (count=0) inherit the accumulated count from prior abandoned
    findings for the same source_file (ADR-104 D9 counter inheritance).
    Fail-soft: errors are logged and suppressed.
    """
    if not entry_ids or count <= 0:
        return

    from body.services.service_registry import service_registry

    try:
        bb_service = await service_registry.get_blackboard_service()
        await bb_service.inherit_remediation_attempt_count(entry_ids, count)
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: failed to inherit attempt count (count=%d): %s",
            count,
            e,
        )


async def _delegate_capped_findings(
    entry_ids: list[str], count: int, delegation: dict[str, Any]
) -> list[str]:
    """
    Delegate to the governor the findings for a source file the test
    remediator will not attempt again (ADR-104 D9 as amended 2026-10-03):
    the inherited remediation_attempt_count has reached the cap, or the
    source cannot be gap-evaluated. The findings become ``indeterminate`` +
    ``human`` with *delegation* recorded — never abandoned, which would leave
    the sensor to re-post them every cycle.

    Returns the entry IDs actually delegated; fail-soft, returns [] on error.
    """
    if not entry_ids:
        return []

    from body.services.service_registry import service_registry

    try:
        bb_service = await service_registry.get_blackboard_service()
        return await bb_service.delegate_remediation_capped_findings(
            entry_ids, count, delegation
        )
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: failed to delegate capped findings (count=%d): %s",
            count,
            e,
        )
        return []


async def _reopen_uncapped_findings(cap_n: int) -> int:
    """
    Take back the findings that were handed to the governor because a symbol's
    tries ran out, when by today's count one of those symbols has tries left.

    Since #1720 a run that failed before the AI was asked is no try, also on
    record. Counting differently does not move a finding that already waits.
    """
    from body.services.service_registry import service_registry

    try:
        bb_service = await service_registry.get_blackboard_service()
        waiting = await bb_service.fetch_delegated_findings(limit=10000)
        reopen: list[str] = []
        for finding in waiting:
            if not str(finding["subject"]).startswith("python::test.runner."):
                continue
            delegation = finding["payload"].get("delegation") or {}
            source_file = finding["payload"].get("source_file")
            for symbol in delegation.get("capped_symbols") or []:
                tries, _ = await _query_symbol_failure_lineage(
                    str(source_file), str(symbol["symbol_name"])
                )
                if tries < cap_n:
                    reopen.append(finding["id"])
                    break
        reopened = await bb_service.reopen_capped_findings(reopen)
    except Exception as e:
        logger.warning("TestRemediatorWorker: could not reopen findings: %s", e)
        return 0
    if reopened:
        logger.info(
            "TestRemediatorWorker: %d finding(s) back from the governor; "
            "their tries were not used up",
            len(reopened),
        )
    return len(reopened)


async def _last_failed_proposal(subject: str) -> dict[str, Any] | None:
    """The lineage's most recent failed proposal, or None (fail-soft)."""
    if not subject:
        return None
    from body.services.service_registry import service_registry

    try:
        bb_service = await service_registry.get_blackboard_service()
        return await bb_service.query_last_failed_proposal_for_subject(subject)
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: could not read last failure for %s: %s", subject, e
        )
        return None


async def _release_entries(entry_ids: list[str], worker_uuid: uuid.UUID) -> int:
    """
    Release claimed findings back to open status.
    Used when proposal creation is skipped by dedup.
    """
    from body.services.service_registry import service_registry

    if not entry_ids:
        return 0

    try:
        blackboard_service = await service_registry.get_blackboard_service()
        return await blackboard_service.release_claimed_entries(
            entry_ids, claimed_by=worker_uuid
        )
    except Exception as e:
        logger.error("TestRemediatorWorker: failed to release entries: %s", e)
        return 0


async def _return_for_reaudit(entry_ids: list[str]) -> int:
    """
    Hand claimed findings back to TestRunnerSensor's re-audit (ADR-045).

    The ADR-133 D4 no-gap path (2026-10-03): the gap evaluator found every
    public symbol tested, so this worker has nothing to generate — but it is
    not the producer and does not decide whether ``test.runner.missing``
    still holds. ``awaiting_reaudit`` lets the sensor's quarantine drain
    resolve it (governed test file now exists) or reopen it (still missing).
    Releasing to ``open`` instead had this worker re-claim it every cycle.
    """
    from body.services.service_registry import service_registry

    if not entry_ids:
        return 0

    try:
        blackboard_service = await service_registry.get_blackboard_service()
        return await blackboard_service.return_claimed_entries_for_reaudit(entry_ids)
    except Exception as e:
        logger.error(
            "TestRemediatorWorker: failed to return entries for reaudit: %s", e
        )
        return 0


async def _can_generate_tests() -> bool:
    """Whether a model is configured to write tests (#1633).

    Fail closed: when it cannot be read, nothing is proposed this cycle.
    """
    from body.services.service_registry import service_registry
    from will.autonomy.test_generation_model import has_test_generation_model

    try:
        async with service_registry.session() as session:
            return await has_test_generation_model(session)
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: could not read the model configuration (%s); "
            "no tests proposed this cycle",
            e,
        )
        return False


async def _get_active_symbol_proposals() -> set[tuple[str, str]]:
    """
    Return (source_file, symbol_name) pairs currently in flight for
    flow.build_test_for_symbol. Prevents duplicate per-symbol proposals.
    Fail open — returns empty set on error (ADR-133 D4).
    """
    from body.services.service_registry import service_registry
    from will.autonomy.proposal_repository import ProposalRepository

    active: set[tuple[str, str]] = set()
    try:
        async with service_registry.session() as session:
            repo = ProposalRepository(session)
            active = await repo.flow_targets(
                _TARGET_FLOW_ID_SYMBOL,
                _ACTIVE_STATUSES,
                ("source_file", "symbol_name"),
            )
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: could not load active symbol proposals (%s). "
            "Proceeding without per-symbol deduplication.",
            e,
        )
    return active


async def _create_symbol_proposal(
    source_file: str,
    symbol_name: str,
    symbol_kind: str,
    signature: str,
    test_file: str,
    findings: list[dict[str, Any]],
) -> str | None:
    """
    Create and persist a flow.build_test_for_symbol proposal for one symbol.

    Safe proposals (approval_required=False) are auto-approved so
    ProposalConsumerWorker can execute them without a separate governor step.
    """
    from body.services.service_registry import service_registry
    from will.autonomy.proposal_repository import ProposalRepository
    from will.autonomy.proposal_state_manager import ProposalStateManager

    proposal = Proposal(
        goal=(
            f"Autonomous test generation: {_TARGET_FLOW_ID_SYMBOL} "
            f"— {source_file}::{symbol_name} ({symbol_kind})"
        ),
        actions=[
            ProposalAction(
                flow_id=_TARGET_FLOW_ID_SYMBOL,
                parameters={
                    "source_file": source_file,
                    "symbol_name": symbol_name,
                    "symbol_kind": symbol_kind,
                    "signature": signature,
                    "write": True,
                },
                order=0,
            )
        ],
        scope=ProposalScope(files=sorted({source_file, test_file})),
        created_by="test_remediator_worker",
        constitutional_constraints={
            "source": "blackboard_findings",
            "rules": list(_TARGET_RULES),
            "symbol_name": symbol_name,
            "symbol_kind": symbol_kind,
            # Evidence link, not deferral: the findings stay released for the
            # file's other symbol proposals (see consequence_finding_ids).
            "addressed_finding_ids": [str(f["id"]) for f in findings],
        },
        # ADR-168 Amendment 2026-10-10 A2: the test is written at execution
        # by CORE's coder; the commit records the actual model (A6).
        provenance=ProposalProvenance(
            anchor_kind="finding",
            anchor_refs=[str(f["id"]) for f in findings],
            problem_owner="core",
            producer=f"core:{_TARGET_FLOW_ID_SYMBOL}",
        ),
    )

    proposal.compute_risk()

    is_valid, errors = proposal.validate()
    if not is_valid:
        logger.warning(
            "TestRemediatorWorker: symbol proposal for '%s::%s' failed validation: %s",
            source_file,
            symbol_name,
            errors,
        )
        return None

    try:
        async with service_registry.session() as session:
            repo = ProposalRepository(session)
            proposal_id = await repo.create(proposal)

            if not proposal.approval_required:
                state_manager = ProposalStateManager(session)
                try:
                    await state_manager.approve(
                        proposal_id,
                        approved_by="autonomous_self_promote",
                        approval_authority="risk_classification.safe_auto_approval",
                    )
                except SafeAutoApprovalDeniedError as denial:
                    # #853 governor ruling 4/6: flow.build_test_for_symbol is a
                    # flow, and no flow is initially authorized for safe
                    # auto-approval. Not eligible is not a persistence
                    # failure — the proposal row already exists (repo.create
                    # above) and was never touched by the denied approve()
                    # call. Commit it in PENDING for principal.governor review
                    # rather than letting the outer except swallow it into a
                    # rollback.
                    logger.warning(
                        "TestRemediatorWorker: symbol proposal for '%s::%s' is "
                        "not eligible for safe auto-approval (%s) — committing "
                        "in PENDING for governor review.",
                        source_file,
                        symbol_name,
                        denial,
                    )
            await session.commit()
        return proposal_id
    except Exception as e:
        logger.error(
            "TestRemediatorWorker: failed to persist symbol proposal for '%s::%s': %s",
            source_file,
            symbol_name,
            e,
        )
        return None


async def _query_symbol_failure_lineage(
    source_file: str,
    symbol_name: str,
) -> tuple[int, str | None]:
    """
    flow.build_test_for_symbol attempts for (source_file, symbol_name), and
    the last attempt's reason. Per-symbol circuit breaker (ADR-133 D4).

    Completed attempts count too (governor 2026-10-20; ADR-104 D10's capped
    no-op loop): this is only asked while the symbol is still a gap, so a
    completed attempt here landed a test the gap check did not credit. Only
    failures counted before, and such a symbol was re-minted without bound
    (one symbol 59 times, 173 extra runs over 31 symbols).

    A failure before the AI was asked is no attempt (#1720). It cannot repeat
    without end: the executor holds a proposal back while the AI cannot be
    asked (will.autonomy.test_generation_model).

    Lineage-based, not time-windowed (ADR-104 D9 as amended 2026-10-03:
    elapsed time is not a materially changed condition). The lineage starts
    after the governor last resolved a delegated test finding for this file
    (``resolved`` + ``human``) — resolving the lane item is the re-arm; time
    never is. The reason is the acceptance gate's first detail when there is
    one, else the proposal's failure_reason.

    Returns (0, None) on error so the caller fails open.
    """
    from sqlalchemy import String, bindparam, text

    from body.services.service_registry import service_registry

    try:
        async with service_registry.session() as session:
            result = await session.execute(
                text(
                    """
                    SELECT p.status, p.failure_reason, p.execution_results
                    FROM core.autonomous_proposals p
                    WHERE (
                        (
                            p.status = 'failed'
                            AND p.failure_reason LIKE 'Actions failed: flow.build_test_for_symbol%'
                        )
                        OR (
                            p.status = 'completed'
                            AND p.actions @> cast('[{"flow_id": "flow.build_test_for_symbol"}]' as jsonb)
                        )
                    )
                      AND p.scope->'files' @> cast(:source_file_json as jsonb)
                      AND p.constitutional_constraints->>'symbol_name' = :symbol_name
                      AND p.updated_at > COALESCE(
                          (
                              SELECT max(b.resolved_at)
                              FROM core.blackboard_entries b
                              WHERE b.entry_type = 'finding'
                                AND b.status = 'resolved'
                                AND b.resolution_mechanism = 'human'
                                AND b.subject LIKE 'python::test.runner.%::' || :source_file
                          ),
                          '-infinity'::timestamptz
                      )
                    ORDER BY p.updated_at DESC
                    """
                ).bindparams(
                    bindparam("source_file_json", type_=String),
                    bindparam("symbol_name", type_=String),
                    bindparam("source_file", type_=String),
                ),
                {
                    "source_file_json": f'["{source_file}"]',
                    "symbol_name": symbol_name,
                    "source_file": source_file,
                },
            )
            rows = [
                row
                for row in result.fetchall()
                if row[0] == "completed" or ai_was_asked(row[2])
            ]
    except Exception as e:
        logger.warning(
            "TestRemediatorWorker: could not query symbol failures "
            "for '%s::%s': %s — defaulting to 0",
            source_file,
            symbol_name,
            e,
        )
        return 0, None
    if not rows:
        return 0, None
    status, failure_reason, execution_results = rows[0]
    if status == "completed":
        return len(rows), _UNCREDITED_LANDING
    return len(rows), failure_detail(failure_reason, execution_results)


_UNCREDITED_LANDING = (
    "a generated test landed, but the gap check still finds the symbol "
    "untested (the test's name is not credited to it)"
)


# Failures recorded before the number of tries was (#1719).
_NOT_ASKED_ERRORS = ("missing required inputs", "prompt_or_client_init_failed")


# ID: ce20c5cb-10d3-462e-a758-009bc86cb24c
def ai_was_asked(execution_results: Any) -> bool:
    """False when a failed build_test_for_symbol run ended before the AI was
    asked. A record that does not say counts as asked."""
    for action in (execution_results or {}).values():
        data = action.get("data") if isinstance(action, dict) else None
        for step in (data or {}).get("steps") or []:
            found = step.get("data") or {}
            if found.get("step_ref") != "generate.test_snippet":
                continue
            if "attempts" in found:
                return bool(found["attempts"])
            return not any(e in str(found.get("error")) for e in _NOT_ASKED_ERRORS)
    return True


# ID: 544e51b0-d2f8-441b-8fe5-fe36b8e15fad
def failure_detail(failure_reason: str | None, execution_results: Any) -> str | None:
    """The most specific reason a build_test_for_symbol attempt failed."""

    def _first_detail(node: Any) -> str | None:
        if isinstance(node, dict):
            details = node.get("details")
            if isinstance(details, list) and details:
                return str(details[0])
            for value in node.values():
                found = _first_detail(value)
                if found:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = _first_detail(value)
                if found:
                    return found
        return None

    # A flow step that raised records only {"error", "step_ref"} (FlowExecutor),
    # no "details"; without this the ledger showed "Actions failed: ...:0".
    def _first_error(node: Any) -> str | None:
        if isinstance(node, dict):
            error = node.get("error")
            if isinstance(error, str) and error:
                step = node.get("step_ref")
                return f"{step}: {error}" if step else error
            for value in node.values():
                found = _first_error(value)
                if found:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = _first_error(value)
                if found:
                    return found
        return None

    return (
        _first_detail(execution_results)
        or _first_error(execution_results)
        or failure_reason
    )
