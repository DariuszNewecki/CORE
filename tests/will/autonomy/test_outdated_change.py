"""A submitted change overtaken by another commit is said, not hidden (#1648)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from shared.infrastructure.bootstrap_registry import BootstrapRegistry
from will.autonomy import outdated_change
from will.autonomy.outdated_change import list_notices, proposal_notice
from will.autonomy.proposal import Proposal, ProposalAction, ProposalStatus


OLD, NEW = "a" * 40, "b" * 40


@pytest.fixture(autouse=True)
def head(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Git:
        def __init__(self, _: Path) -> None: ...

        def get_current_commit(self) -> str:
            return NEW

    monkeypatch.setattr(BootstrapRegistry, "get_repo_path", lambda: Path("/repo"))
    monkeypatch.setattr(outdated_change, "GitService", _Git)


def _change(sha: str | None, status: ProposalStatus, **kwargs: object) -> Proposal:
    parameters = {"validated_base_sha": sha} if sha else {}
    action = ProposalAction(
        action_id="assisted.apply_diff", parameters=parameters, order=0
    )
    return Proposal(goal="Second change", actions=[action], status=status, **kwargs)


def _failed(ago: timedelta, executing: str = NEW) -> Proposal:
    data = {"validated_base_sha": OLD, "executing_sha": executing}
    return _change(
        OLD,
        ProposalStatus.FAILED,
        execution_completed_at=datetime.now(UTC) - ago,
        execution_results={"assisted.apply_diff:0": {"ok": False, "data": data}},
    )


@pytest.mark.parametrize("status", [ProposalStatus.PENDING, ProposalStatus.APPROVED])
def test_a_waiting_change_that_was_overtaken(status: ProposalStatus) -> None:
    notice = proposal_notice(_change(OLD, status))
    assert notice is not None
    assert "can no longer run" in notice and OLD[:8] in notice and NEW[:8] in notice
    assert "What to do next" in notice


def test_nothing_is_said_when_nothing_is_wrong() -> None:
    assert proposal_notice(_change(NEW, ProposalStatus.PENDING)) is None
    assert proposal_notice(_change(None, ProposalStatus.PENDING)) is None
    assert proposal_notice(_change(OLD, ProposalStatus.COMPLETED)) is None
    # Failed for another reason: the commits are the same.
    assert proposal_notice(_failed(timedelta(0), executing=OLD)) is None


def test_git_that_cannot_answer_is_no_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    def _broken(_: Path) -> None:
        raise RuntimeError("no git")

    monkeypatch.setattr(outdated_change, "GitService", _broken)
    assert proposal_notice(_change(OLD, ProposalStatus.PENDING)) is None


def test_the_list_names_a_recent_failure_and_drops_an_old_one() -> None:
    recent, old = _failed(timedelta(hours=1)), _failed(timedelta(days=4))
    lines = list_notices([recent, old, _change(NEW, ProposalStatus.PENDING)])
    assert len(lines) == 1
    assert lines[0].startswith(f"{recent.proposal_id} (Second change)")
    assert "NOT carried out" in lines[0] and "What to do next" in lines[0]


async def test_recent_failures_are_asked_for_the_same_window() -> None:
    service = AsyncMock()
    await outdated_change.recently_failed(service)
    since = service.submitted_changes_failed_since.await_args.args[0]
    assert timedelta(hours=71) < datetime.now(UTC) - since < timedelta(hours=73)
