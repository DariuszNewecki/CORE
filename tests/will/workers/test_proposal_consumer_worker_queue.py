"""#1609: what waits for or from the governor goes ahead of CORE's own work."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.exceptions import GovernanceInstrumentError
from tests.will.workers.test_proposal_consumer_worker_lifecycle_gating import (
    _make_worker_instance,
    _result,
)
from will.workers import proposal_consumer_worker as module


@pytest.fixture(autouse=True)
def _no_alarm_to_close(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closing needs a database: tests/will/workers/test_alarms_close_themselves.py."""
    monkeypatch.setattr(
        "will.workers.proposal_consumer_worker._close_spend_cap_alarms", AsyncMock()
    )


def _p(pid: str, authority: str = "risk_classification.safe_auto_approval", **kw):
    fields = {
        "proposal_id": pid,
        "goal": pid,
        "approval_authority": authority,
        "actions": [],
        "approval_required": True,
        "validation_results": {},
    }
    return SimpleNamespace(**(fields | kw))


GOV = "principal.governor"


async def _run(batch: list[dict], waits: bool) -> list[str]:
    worker = _make_worker_instance()
    worker._load_approved_proposals = AsyncMock(return_value=batch)
    worker._governor_work_waits = AsyncMock(return_value=waits)
    executor = MagicMock(execute=AsyncMock(return_value=_result("completed")))
    with (
        patch(
            "will.autonomy.proposal_executor.ProposalExecutor", return_value=executor
        ),
        patch.object(module, "apply_success_effects", AsyncMock()),
        patch.object(module, "release_executing_proposals", AsyncMock(return_value=0)),
    ):
        await worker.run()
    return [call.args[0] for call in executor.execute.await_args_list]


@pytest.mark.parametrize(
    ("waits", "ran"), [(True, ["g", "g2"]), (False, ["g", "g2", "a"])]
)
async def test_own_work_steps_aside_only_when_the_governors_waits(
    waits: bool, ran: list[str]
) -> None:
    batch = [
        {"proposal_id": "g", "goal": "g", "by_governor": True},
        {"proposal_id": "g2", "goal": "g2", "by_governor": True},
        {"proposal_id": "a", "goal": "a", "by_governor": False},
    ]
    assert await _run(batch, waits) == ran


def _database(queue: list, pending: list | None = None):
    repo = MagicMock()
    repo.execution_queue = AsyncMock(
        side_effect=lambda limit, without_flow=None: [
            p for p in queue if not (without_flow and p.actions)
        ]
    )
    repo.list_by_status = AsyncMock(return_value=pending or [])
    session = MagicMock(__aenter__=AsyncMock(), __aexit__=AsyncMock(return_value=False))
    return (
        patch(
            "will.autonomy.proposal_repository.ProposalRepository", return_value=repo
        ),
        patch(
            "body.services.service_registry.service_registry.session",
            return_value=session,
        ),
    )


@pytest.mark.parametrize(
    ("queue", "pending", "expected"),
    [
        ([_p("a")], [], False),
        ([_p("done", GOV)], [], False),
        ([_p("new", GOV)], [], True),
        ([], [_p("fresh")], True),
        ([], [_p("tried", validation_results={"pre_approval_run": True})], False),
    ],
)
async def test_what_counts_as_the_governors_work(queue, pending, expected) -> None:
    repo, session = _database(queue, pending)
    with repo, session:
        waits = await _make_worker_instance()._governor_work_waits({"done"})
    assert waits is expected


@pytest.mark.parametrize(
    ("no_model", "over_cap", "not_askable", "findings"),
    [
        (None, "cap", None, 1),
        ("no model is configured", None, None, 0),
        (None, None, "the prompt wants more", 0),
    ],
)
async def test_tests_that_cannot_run_do_not_block_other_work(
    no_model: str | None, over_cap: str | None, not_askable: str | None, findings: int
) -> None:
    """#1633, ADR-172: they wait; only the cap is something to tell a person."""
    worker = _make_worker_instance()
    worker.post_finding = AsyncMock()
    test = _p("t", actions=[SimpleNamespace(ref_id="flow.build_test_for_symbol")])
    repo, session = _database([test, _p("fix")])

    def refusal(instrument: str, reason: str | None) -> AsyncMock:
        return AsyncMock(
            side_effect=reason
            and GovernanceInstrumentError(instrument=instrument, reason=reason)
        )

    with (
        repo,
        session,
        patch.object(
            module, "refuse_when_no_model", refusal("test_generation_model", no_model)
        ),
        patch.object(
            module,
            "refuse_when_daily_spend_cap_reached",
            refusal("daily_spend_cap", over_cap),
        ),
        patch.object(
            module,
            "refuse_when_ai_cannot_be_asked",
            refusal("test_generation_prompt", not_askable),
        ),
    ):
        loaded = await worker._load_approved_proposals()
    assert [p["proposal_id"] for p in loaded] == ["fix"]
    assert worker.post_finding.await_count == findings


async def test_a_waiting_test_does_not_count_as_the_governors_work() -> None:
    test = _p("t", GOV, actions=[SimpleNamespace(ref_id="flow.build_test_for_symbol")])
    repo, session = _database([test])
    with repo, session:
        assert not await _make_worker_instance()._governor_work_waits(set())
