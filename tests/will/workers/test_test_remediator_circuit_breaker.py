"""
Unit tests for TestRemediatorWorker ADR-104 D9 circuit breaker.

When the inherited remediation_attempt_count for a source_file equals or
exceeds cap_n, the worker MUST abandon findings immediately (no proposal
created, post_observation called ONCE with a stable per-source-file subject)
and continue to the next source_file.

Stable subject contract: the cap_reached observation uses
`blackboard.remediation_cap_reached::<source_file>` (not per-finding UUID)
so F-19's `created_24h` counter does not accumulate a new distinct subject
each sensor cycle for permanently-capped files.

When inherited < cap_n the normal proposal-creation path runs.

No real DB needed — all collaborators are mocked.
"""

from __future__ import annotations

import contextlib
from unittest.mock import ANY, AsyncMock, MagicMock, patch


# ---------------------------------------------------------------------------
# Worker factory
# ---------------------------------------------------------------------------


def _make_worker() -> object:
    from will.workers.test_remediator.worker import TestRemediatorWorker

    w = object.__new__(TestRemediatorWorker)
    w._declaration = {}
    w._core_context = MagicMock()
    w._worker_uuid = "worker-uuid-test"
    # Stub blackboard posting methods
    w.post_heartbeat = AsyncMock()
    w.post_report = AsyncMock()
    w.post_observation = AsyncMock()
    return w


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FINDING = {
    "id": "entry-id-1",
    "payload": {"source_file": "src/foo/bar.py"},
}
_SOURCE_FILE = "src/foo/bar.py"
_CAP_N = 3


def _patch_operations(**overrides):  # type: ignore[no-untyped-def]
    """
    Return a dict of patches for all _operations helpers used by run().
    Callers can override individual mocks via keyword arguments.
    """
    _gap_result = MagicMock()
    _gap_result.ok = True
    _gap_result.data = {
        "gaps": [{"name": "sym", "kind": "function", "signature": "def sym()"}],
        "test_file": "tests/foo/test_bar.py",
        "covered_count": 0,
    }
    defaults = {
        "will.workers.test_remediator.worker._reopen_uncapped_findings": AsyncMock(
            return_value=0
        ),
        "will.workers.test_remediator.worker._load_open_findings": AsyncMock(
            return_value=[_FINDING]
        ),
        "will.workers.test_remediator.worker._can_generate_tests": AsyncMock(
            return_value=True
        ),
        "will.workers.test_remediator.worker._get_active_symbol_proposals": AsyncMock(
            return_value=set()
        ),
        "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
            return_value=0
        ),
        "will.workers.test_remediator.worker._query_symbol_failure_lineage": AsyncMock(
            return_value=(0, None)
        ),
        "will.workers.test_remediator.worker._delegate_capped_findings": AsyncMock(
            return_value=["entry-id-1"]
        ),
        "will.workers.test_remediator.worker._create_symbol_proposal": AsyncMock(
            return_value="proposal-id-1"
        ),
        "will.workers.test_remediator.worker._last_failed_proposal": AsyncMock(
            return_value=None
        ),
        "will.workers.test_remediator.worker._inherit_attempt_count": AsyncMock(),
        "will.workers.test_remediator.worker._release_entries": AsyncMock(
            return_value=1
        ),
        "body.evaluators.test_gap_evaluator.TestGapEvaluator": MagicMock(
            return_value=MagicMock(execute=AsyncMock(return_value=_gap_result))
        ),
    }
    defaults.update(overrides)
    return defaults


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_circuit_breaker_fires_when_inherited_equals_cap() -> None:
    """
    inherited == cap_n (3 == 3) → _delegate_capped_findings called (ADR-104 D9
    as amended 2026-10-03), post_observation called, _create_proposal NOT called.
    """
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=_CAP_N
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    delegate = patches["will.workers.test_remediator.worker._delegate_capped_findings"]
    delegate.assert_awaited_once()
    entry_ids, count, delegation = delegate.await_args.args
    assert (entry_ids, count) == (["entry-id-1"], _CAP_N)
    assert delegation["reason"] == "failure_cap_delegated"
    assert delegation["attempt_count"] == _CAP_N
    worker.post_observation.assert_awaited_once()  # type: ignore[attr-defined]
    call_kwargs = worker.post_observation.await_args.kwargs  # type: ignore[attr-defined]
    # Stable subject per source_file — NOT per finding UUID — so F-19 does not
    # accumulate a new distinct subject each sensor cycle for capped files.
    assert (
        call_kwargs["subject"] == f"blackboard.remediation_cap_reached::{_SOURCE_FILE}"
    )
    call_payload = call_kwargs["payload"]
    assert call_payload["reason"] == "failure_cap_delegated"
    assert call_payload["source_file"] == _SOURCE_FILE
    assert "delegated_entry_ids" in call_payload
    patches[
        "will.workers.test_remediator.worker._create_symbol_proposal"
    ].assert_not_awaited()


async def test_circuit_breaker_fires_when_inherited_exceeds_cap() -> None:
    """
    inherited > cap_n (5 > 3) → same outcome as equals case.
    """
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=5
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    patches[
        "will.workers.test_remediator.worker._create_symbol_proposal"
    ].assert_not_awaited()
    patches[
        "will.workers.test_remediator.worker._delegate_capped_findings"
    ].assert_awaited_once()


async def test_circuit_breaker_skips_when_inherited_below_cap() -> None:
    """
    inherited < cap_n (2 < 3) → normal path: proposal created, findings
    released (#773 T5.3 — never deferred; no finding here carries symbol
    identity reliable enough to link to one specific proposal).
    """
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=2
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    patches[
        "will.workers.test_remediator.worker._delegate_capped_findings"
    ].assert_not_awaited()
    patches[
        "will.workers.test_remediator.worker._create_symbol_proposal"
    ].assert_awaited_once()
    patches[
        "will.workers.test_remediator.worker._inherit_attempt_count"
    ].assert_awaited_once_with(["entry-id-1"], 2)
    patches[
        "will.workers.test_remediator.worker._release_entries"
    ].assert_awaited_once_with(["entry-id-1"], ANY)


async def test_circuit_breaker_skips_when_no_prior_abandoned_findings() -> None:
    """
    inherited == 0 → normal path with no inheritance step.
    """
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=0
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    patches[
        "will.workers.test_remediator.worker._delegate_capped_findings"
    ].assert_not_awaited()
    patches[
        "will.workers.test_remediator.worker._inherit_attempt_count"
    ].assert_not_awaited()
    patches[
        "will.workers.test_remediator.worker._create_symbol_proposal"
    ].assert_awaited_once()


async def test_circuit_breaker_multiple_findings_posts_once() -> None:
    """
    When multiple findings are delegated for the same capped source_file,
    post_observation is called ONCE (not once per finding) with the stable
    per-source-file subject. This prevents UUID-per-finding subjects from
    polluting F-19's created_24h counter each sensor cycle.
    """
    two_findings = [
        {"id": "entry-id-1", "payload": {"source_file": _SOURCE_FILE}},
        {"id": "entry-id-2", "payload": {"source_file": _SOURCE_FILE}},
    ]
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._load_open_findings": AsyncMock(
                return_value=two_findings
            ),
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=_CAP_N
            ),
            "will.workers.test_remediator.worker._delegate_capped_findings": AsyncMock(
                return_value=["entry-id-1", "entry-id-2"]
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    # ONE observation regardless of how many findings were delegated.
    worker.post_observation.assert_awaited_once()  # type: ignore[attr-defined]
    call_kwargs = worker.post_observation.await_args.kwargs  # type: ignore[attr-defined]
    assert (
        call_kwargs["subject"] == f"blackboard.remediation_cap_reached::{_SOURCE_FILE}"
    )
    payload = call_kwargs["payload"]
    assert set(payload["delegated_entry_ids"]) == {"entry-id-1", "entry-id-2"}


async def test_report_includes_proposals_skipped_cap() -> None:
    """proposals_skipped_cap counter appears in the post_report payload."""
    worker = _make_worker()
    patches = _patch_operations(
        **{
            "will.workers.test_remediator.worker._query_source_file_attempt_count": AsyncMock(
                return_value=_CAP_N
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    report_payload = worker.post_report.await_args.kwargs["payload"]  # type: ignore[attr-defined]
    assert report_payload["proposals_skipped_cap"] == 1
    assert report_payload["proposals_created"] == 0
    # Fully covered files are reported under their real name (was mislabelled
    # "proposals_skipped_dedup", which suggested a dedup that never happened).
    assert "source_files_complete" in report_payload
    assert "proposals_skipped_dedup" not in report_payload


async def test_no_gaps_is_reported_not_posted_as_a_finding() -> None:
    """D5 (2026-10-03): a source file the gap evaluator finds complete is
    informational evidence. It is posted as a report, never as a terminal
    finding (as a finding it was ~157k rows a week, 85% of all findings)."""
    worker = _make_worker()
    complete = MagicMock(ok=True, data={"gaps": [], "covered_count": 4})
    patches = _patch_operations(
        **{
            "body.evaluators.test_gap_evaluator.TestGapEvaluator": MagicMock(
                return_value=MagicMock(execute=AsyncMock(return_value=complete))
            ),
        }
    )

    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "shared.infrastructure.intent.operational_config.load_operational_config",
                return_value=MagicMock(blackboard=MagicMock(remediation_cap_n=_CAP_N)),
            )
        )
        for target, mock in patches.items():
            stack.enter_context(patch(target, mock))
        await worker.run()  # type: ignore[attr-defined]

    subjects = [c.kwargs["subject"] for c in worker.post_report.await_args_list]  # type: ignore[attr-defined]
    assert f"test.coverage.complete::{_SOURCE_FILE}" in subjects
    worker.post_observation.assert_not_awaited()  # type: ignore[attr-defined]
