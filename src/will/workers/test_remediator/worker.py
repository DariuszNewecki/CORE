# src/will/workers/test_remediator/worker.py
"""
TestRemediatorWorker - Routes test signals to autonomous test generation.

Constitutional role: acting worker, remediation phase.

Responsibility (from .intent/workers/test_remediator.yaml):
  Consume open `python::test.runner.missing` and `python::test.runner.failure`
  findings from the Blackboard (ADR-091 D2 canonical subject format). For each
  source_file, call TestGapEvaluator (ADR-133 D1/D2) to identify which public
  symbols lack test coverage. Create one flow.build_test_for_symbol proposal per
  untested symbol (ADR-133 D3/D4). Dedup and circuit-break per (source_file,
  symbol_name) pair.

The autonomous test loop this participates in:

  TestRunnerSensor (sensing)
      posts python::test.runner.missing::<source_file> and
            python::test.runner.failure::<test_file>::<test_name> findings
          ↓
  TestRemediatorWorker (acting)  ← THIS WORKER
      reads open findings from Blackboard
      groups findings by source_file
      calls TestGapEvaluator per source_file → GapReport
      creates one flow.build_test_for_symbol proposal per untested symbol
      releases findings back to open (see #773 T5.3 note below) — the next
      cycle re-evaluates once a gap closes
          ↓
  ProposalConsumerWorker
      executes APPROVED proposals via ProposalExecutor
          ↓
  TestRunnerSensor runs again
      confirms the test is now present / passing

Design constraints:
- No LLM calls (TestGapEvaluator is AST-only)
- No direct file writes
- Dedup is per (source_file, symbol_name) pair
- File-level circuit breaker (inherited count) applies before gap evaluation
- Per-symbol circuit breaker (proposal failures) applies per symbol

#773 T5.3 (2026-08-29): this worker does NOT defer Blackboard entries to any
symbol proposal. It previously deferred every entry for a source_file to the
FIRST symbol proposal created that cycle — a fabricated Finding->Proposal
link for every sibling symbol, since neither finding type carries symbol
identity that reliably maps to one specific proposal.
`python::test.runner.missing` is file-level by construction (no test file
exists at all — not one symbol's concern). `python::test.runner.failure`'s
test_name only exact-matches a symbol for auto-generated tests, and even
then TestGapEvaluator's presence-based (not pass/fail-based) covered/gap
split means that symbol is excluded from `gaps` and never gets a proposal
here — failing-test repair was never in flow.build_test_for_symbol's scope
(ADR-133: "existing passing tests are preserved"). CORE prefers an honest,
unlinked, released finding over a false attribution; see #844 for future
failing-test remediation and richer finding identity as its own design.
"""

from __future__ import annotations

from typing import Any

from shared.logger import getLogger
from shared.workers.base import Worker

from ._operations import (
    _can_generate_tests,
    _create_symbol_proposal,
    _delegate_capped_findings,
    _get_active_symbol_proposals,
    _inherit_attempt_count,
    _last_failed_proposal,
    _load_open_findings,
    _query_source_file_attempt_count,
    _query_symbol_failure_lineage,
    _release_entries,
    _reopen_uncapped_findings,
    _return_for_reaudit,
)


logger = getLogger(__name__)


def _pending_source(core_context: Any) -> Any:
    """The delivery branch's reader of a waiting test file, or None."""
    git_service = getattr(core_context, "git_service", None)
    if git_service is None:
        return None
    from body.infrastructure.delivery_branch import DeliveryBranch

    return DeliveryBranch(git_service).pending_source


# ID: e9f2a4b6-c1d8-4e3f-9a5b-7c8d1e2f3a4b
class TestRemediatorWorker(Worker):
    """
    Acting worker that converts Blackboard test findings into per-symbol proposals.

    Claims open `python::test.runner.missing` and `python::test.runner.failure`
    findings (ADR-091 D2), calls TestGapEvaluator per source_file, and creates
    one flow.build_test_for_symbol proposal per untested public symbol (ADR-133 D4).
    Dedup and circuit-breaking operate at (source_file, symbol_name) granularity.
    """

    __test__ = False

    declaration_name = "test_remediator"

    def __init__(
        self, core_context: Any = None, declaration_name: str = "", **kwargs: Any
    ) -> None:
        """Accept daemon kwargs — stores core_context for symmetry with siblings."""
        super().__init__(declaration_name=declaration_name)
        self._core_context = core_context

    # ID: f1a3b5c7-d2e4-4f6a-8b9c-1d2e3f4a5b6c
    async def run(self) -> None:
        """
        Core work unit (ADR-133 D4):
        1. Claim open python::test.runner.missing + python::test.runner.failure findings
        2. Group findings by payload["source_file"]
        3. For each source_file:
           a. File-level circuit breaker: abandon immediately if inherited count >= cap_n
           b. Call TestGapEvaluator → GapReport (AST-only, no LLM)
           c. If no gaps: report test.coverage.complete, release findings
           d. For each untested symbol, when a model is configured (#1633):
              - Dedup skip if active flow.build_test_for_symbol proposal exists
              - Per-symbol circuit breaker: skip if recent symbol failures >= cap_n
              - Create flow.build_test_for_symbol proposal
           e. Release findings back to open (#773 T5.3 — see module docstring;
              no finding here carries symbol identity reliable enough to
              defer to any one specific proposal)
        4. Post blackboard report
        """
        from pathlib import Path

        from body.evaluators.test_gap_evaluator import TestGapEvaluator
        from shared.infrastructure.intent.operational_config import (
            load_operational_config,
        )

        cap_n = load_operational_config().blackboard.remediation_cap_n

        repo_root: Path | None = None
        if self._core_context is not None:
            try:
                repo_root = self._core_context.git_service.repo_path
            except Exception:
                pass
        if repo_root is None:
            from shared.infrastructure.intent.law_roots import configured_repo_root

            repo_root = configured_repo_root()

        await self.post_heartbeat()

        await _reopen_uncapped_findings(cap_n)
        open_findings = await _load_open_findings(self._worker_uuid)

        if not open_findings:
            # #765/T1.3: post a positive all-clear record rather than only a
            # heartbeat. A bare return left "nothing to do" indistinguishable
            # from a cycle that never reached this point; the report makes the
            # clean result an observable fact.
            logger.info("TestRemediatorWorker: no open test findings")
            await self.post_report(
                subject="test_remediator.run.complete",
                payload={
                    "open_findings": 0,
                    "proposals_created": 0,
                    "message": "No open test findings to remediate.",
                },
            )
            return

        logger.info(
            "TestRemediatorWorker: %d open findings to process",
            len(open_findings),
        )

        by_source: dict[str, list[dict[str, Any]]] = {}
        for finding in open_findings:
            source_file = (finding.get("payload") or {}).get("source_file")
            if not source_file:
                continue
            by_source.setdefault(source_file, []).append(finding)

        active_symbol_proposals = await _get_active_symbol_proposals()
        # #1633: without a model every proposal would fail at once. The
        # findings stay open and are picked up once a model is configured.
        can_generate = await _can_generate_tests()
        if not can_generate:
            logger.info("TestRemediatorWorker: no model configured; no tests proposed")
        # Tests waiting on CORE's delivery branch count as coverage: they
        # are not on HEAD until their pull request merges.
        evaluator = TestGapEvaluator(
            repo_root=repo_root, pending_source=_pending_source(self._core_context)
        )

        proposals_created: list[str] = []
        source_files_skipped: list[str] = []
        entries_deferred: int = 0
        entries_released: int = 0
        entries_returned_for_reaudit: int = 0
        proposals_skipped_cap: int = 0
        symbols_skipped_dedup: int = 0
        symbols_waiting_for_model: int = 0

        for source_file, findings in by_source.items():
            entry_ids = [f["id"] for f in findings]

            # File-level circuit breaker: inherited abandoned count. At the
            # cap the findings go to the governor once (ADR-104 D9 as amended
            # 2026-10-03), carrying the last failed proposal.
            inherited = await _query_source_file_attempt_count(source_file)
            if inherited >= cap_n:
                last = await _last_failed_proposal(
                    str(findings[0].get("subject") or "")
                )
                delegated_ids = await _delegate_capped_findings(
                    entry_ids,
                    inherited,
                    {
                        "reason": "failure_cap_delegated",
                        "detail": (last or {}).get("failure_reason")
                        or "test generation attempts exhausted for this source file",
                        "proposal_id": (last or {}).get("proposal_id"),
                        "attempted_actions": (last or {}).get("actions"),
                        "attempt_count": inherited,
                    },
                )
                proposals_skipped_cap += 1
                # Stable subject (source_file path, not finding UUID) — prevents one
                # unique cap_reached subject per sensor cycle from flooding F-19's
                # created_24h/stuck_24h counts. The first appearance sets first_seen;
                # subsequent posts to the same subject leave first_seen unchanged.
                if delegated_ids:
                    await self.post_observation(
                        subject=f"blackboard.remediation_cap_reached::{source_file}",
                        payload={
                            "source_file": source_file,
                            "reason": "failure_cap_delegated",
                            "remediation_cap_n": cap_n,
                            "inherited_count": inherited,
                            "delegated_entry_ids": delegated_ids,
                        },
                        status="abandoned",
                    )
                logger.warning(
                    "TestRemediatorWorker: '%s' — file-level cap exhausted "
                    "(inherited=%d, cap=%d); %d finding(s) delegated to the governor",
                    source_file,
                    inherited,
                    cap_n,
                    len(delegated_ids),
                )
                continue

            # Gap evaluation (ADR-133 D1/D2): AST-only, no LLM.
            gap_result = await evaluator.execute(source_file=source_file)

            if not gap_result.ok:
                error = gap_result.data.get("error", "unknown")
                logger.warning(
                    "TestRemediatorWorker: gap evaluation failed for '%s': %s — "
                    "delegating findings; source must be fixed before tests can be generated",
                    source_file,
                    error,
                )
                delegated_ids = await _delegate_capped_findings(
                    entry_ids,
                    inherited,
                    {
                        "reason": "gap_evaluation_failed",
                        "detail": str(error),
                        "attempted_actions": "test_gap_evaluation",
                        "attempt_count": inherited,
                    },
                )
                if delegated_ids:
                    await self.post_observation(
                        subject=f"blackboard.remediation_cap_reached::{source_file}",
                        payload={
                            "source_file": source_file,
                            "reason": "gap_evaluation_failed",
                            "error": error,
                            "delegated_entry_ids": delegated_ids,
                        },
                        status="abandoned",
                    )
                proposals_skipped_cap += 1
                continue

            gaps = gap_result.data.get("gaps", [])
            test_file = gap_result.data.get("test_file", "")

            if not gaps:
                logger.info(
                    "TestRemediatorWorker: '%s' — no gaps found (%d already covered); "
                    "releasing findings",
                    source_file,
                    gap_result.data.get("covered_count", 0),
                )
                # Informational evidence, not work: a report, never a finding
                # (D5, 2026-10-03 — as a terminal finding it was 85% of all
                # findings, ~157k a week, inflating every finding-based rate).
                await self.post_report(
                    subject=f"test.coverage.complete::{source_file}",
                    payload={
                        "source_file": source_file,
                        "covered_count": gap_result.data.get("covered_count", 0),
                    },
                )
                # ADR-133 D4 no-gap disposition (2026-10-03): a missing-test
                # finding goes back to TestRunnerSensor's re-audit, which
                # resolves it now that the tests exist — never to `open`,
                # where this worker re-claimed it every cycle. Other findings
                # (test.runner.failure) keep the release path; a failure with
                # no symbol gaps is a separate lifecycle case.
                missing_ids = [
                    f["id"]
                    for f in findings
                    if "::test.runner.missing::" in str(f.get("subject") or "")
                ]
                other_ids = [i for i in entry_ids if i not in missing_ids]
                entries_returned_for_reaudit += await _return_for_reaudit(missing_ids)
                entries_released += await _release_entries(other_ids, self._worker_uuid)
                source_files_skipped.append(source_file)
                continue

            # Per-symbol proposals (ADR-133 D3/D4). A symbol whose lineage has
            # exhausted cap_n attempts is skipped for good — no time window
            # (ADR-104 D9 as amended 2026-10-03). When every remaining gap is
            # capped, the file's findings are delegated to the governor once.
            capped_symbols: list[dict[str, Any]] = []
            autonomous_work_left = False
            for gap in gaps:
                if not can_generate:
                    autonomous_work_left = True
                    symbols_waiting_for_model += 1
                    continue
                symbol_name = gap["name"]
                symbol_kind = gap["kind"]
                signature = gap["signature"]
                sym_key = (source_file, symbol_name)

                if sym_key in active_symbol_proposals:
                    autonomous_work_left = True
                    symbols_skipped_dedup += 1
                    logger.debug(
                        "TestRemediatorWorker: skipping '%s::%s' — "
                        "active proposal exists",
                        source_file,
                        symbol_name,
                    )
                    continue

                sym_failures, last_failure = await _query_symbol_failure_lineage(
                    source_file, symbol_name
                )
                if sym_failures >= cap_n:
                    capped_symbols.append(
                        {
                            "symbol_name": symbol_name,
                            "attempt_count": sym_failures,
                            "last_failure": last_failure,
                        }
                    )
                    proposals_skipped_cap += 1
                    logger.warning(
                        "TestRemediatorWorker: '%s::%s' — per-symbol cap reached "
                        "(failures=%d, cap=%d); skipping",
                        source_file,
                        symbol_name,
                        sym_failures,
                        cap_n,
                    )
                    continue

                autonomous_work_left = True
                proposal_id = await _create_symbol_proposal(
                    source_file=source_file,
                    symbol_name=symbol_name,
                    symbol_kind=symbol_kind,
                    signature=signature,
                    test_file=test_file,
                    findings=findings,
                )

                if proposal_id:
                    proposals_created.append(f"{source_file}::{symbol_name}")
                    logger.info(
                        "TestRemediatorWorker: created symbol proposal '%s' for %s::%s",
                        proposal_id,
                        source_file,
                        symbol_name,
                    )

            # #773 T5.3: entries carry no reliable, exact one-to-one symbol
            # identity that maps to a specific proposal, at either finding
            # type. `test.runner.missing` is inherently file-level (no
            # symbol at all — a missing test *file* isn't one symbol's
            # concern). `test.runner.failure`'s test_name only exact-matches
            # a symbol for auto-generated tests, and TestGapEvaluator's
            # presence-based (not pass/fail-based) covered/gap split means
            # that symbol is by definition excluded from `gaps` — no
            # proposal is ever created for it here, in this or any cycle,
            # under flow.build_test_for_symbol's current scope (ADR-133:
            # "existing passing tests are preserved"; failing-test repair
            # was never in scope). Deferring to any proposal — first or
            # otherwise — would be a fabricated Finding->Proposal link.
            # Investigation (T5.3, 2026-08-29) invalidated the "pick the
            # right sibling proposal" premise the fan-out design assumed;
            # correcting the false attribution, not building fan-out
            # infrastructure the persisted data can't honestly support.
            # See #844 for future failing-test remediation / richer finding
            # identity as its own design.
            #
            # Entries are always released here — never deferred — so the
            # next cycle re-evaluates once the relevant gap closes (a test
            # file lands, or a symbol proposal completes). Convergence:
            # once a proposal is created, _get_active_symbol_proposals
            # picks it up on the *next* cycle (queried fresh at the top of
            # run(), not updated mid-cycle) and the existing dedup check
            # above skips re-creating it — identical in shape to the
            # pre-existing all-dedup-skipped release path, not a new
            # hot loop.
            if capped_symbols and not autonomous_work_left:
                first = capped_symbols[0]
                delegated_ids = await _delegate_capped_findings(
                    entry_ids,
                    max(c["attempt_count"] for c in capped_symbols),
                    {
                        "reason": "failure_cap_delegated",
                        "detail": first["last_failure"]
                        or "test generation attempts exhausted for this symbol",
                        "source_file": source_file,
                        "symbol_name": first["symbol_name"],
                        "attempted_actions": "flow.build_test_for_symbol",
                        "attempt_count": first["attempt_count"],
                        "capped_symbols": capped_symbols,
                    },
                )
                if delegated_ids:
                    await self.post_observation(
                        subject=f"blackboard.remediation_cap_reached::{source_file}",
                        payload={
                            "source_file": source_file,
                            "reason": "failure_cap_delegated",
                            "remediation_cap_n": cap_n,
                            "capped_symbols": [
                                c["symbol_name"] for c in capped_symbols
                            ],
                            "delegated_entry_ids": delegated_ids,
                        },
                        status="abandoned",
                    )
                continue

            if inherited > 0:
                await _inherit_attempt_count(entry_ids, inherited)
            entries_released += await _release_entries(entry_ids, self._worker_uuid)

        await self.post_report(
            subject="test_remediator.completed",
            payload={
                "open_findings": len(open_findings),
                "source_files": len(by_source),
                "proposals_created": len(proposals_created),
                # Files with no remaining gaps (fully covered). Formerly
                # mislabelled "proposals_skipped_dedup": nothing here is a dedup.
                "source_files_complete": len(source_files_skipped),
                "proposals_skipped_cap": proposals_skipped_cap,
                "symbols_skipped_dedup": symbols_skipped_dedup,
                "symbols_waiting_for_model": symbols_waiting_for_model,
                "entries_deferred": entries_deferred,
                "entries_released": entries_released,
                "entries_returned_for_reaudit": entries_returned_for_reaudit,
                "created_proposals": proposals_created,
                "skipped_source_files": source_files_skipped,
            },
        )

        logger.info(
            "TestRemediatorWorker: done — %d proposals created, %d source_files "
            "skipped (no gaps), %d skipped (cap), %d symbols skipped (dedup), "
            "%d entries deferred, %d entries released",
            len(proposals_created),
            len(source_files_skipped),
            proposals_skipped_cap,
            symbols_skipped_dedup,
            entries_deferred,
            entries_released,
        )
