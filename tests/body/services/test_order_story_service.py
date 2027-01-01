# tests/body/services/test_order_story_service.py
"""What the story of an order is read from: the running release, and the database."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from body.services import order_story_service
from body.services.blackboard_service.blackboard_query_service import (
    BlackboardQueryService,
)
from body.services.order_story_service import OrderStoryService, check_running_release
from shared.infrastructure.git_service import GitService


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    )  # fmt: skip
    return done.stdout.strip()


@pytest.fixture
def commits(tmp_path: Path) -> tuple[GitService, str, str]:
    """A clone with two commits: the older and the newer one."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shas = []
    for message in ("one", "two"):
        _git(repo, "commit", "-q", "--allow-empty", "-m", message)
        shas.append(_git(repo, "rev-parse", "HEAD"))
    return GitService(repo), shas[0], shas[1]


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Install a release of the given commit; without a call there is none."""
    path = tmp_path / "core-release.json"
    monkeypatch.setattr(order_story_service, "release_metadata_path", lambda: path)

    def install(sha: str) -> None:
        path.write_text(json.dumps({"sha": sha, "wheel_sha256": "d" * 64}))

    return install


def test_yes_and_no(commits: tuple[GitService, str, str], release: Any) -> None:
    git, older, newer = commits
    release(newer)
    contained = check_running_release(git, older)
    assert (contained.answer, contained.release_commit) == ("yes", newer)
    release(older)
    assert check_running_release(git, newer).answer == "no"


def test_a_commit_unknown_to_the_clone(
    commits: tuple[GitService, str, str], release: Any
) -> None:
    git, older, _ = commits
    release(older)
    check = check_running_release(git, "e" * 40)
    assert check.answer == "unknown"
    assert check.release_commit == older
    assert "could not compare" in check.reason


def test_not_a_deployed_release_or_an_unreadable_one(
    commits: tuple[GitService, str, str], release: Any
) -> None:
    git, older, _ = commits
    check = check_running_release(git, older)
    assert check.answer == "unknown"
    assert "not a deployed release" in check.reason
    release("not a commit")
    assert check_running_release(git, older).answer == "unknown"
    release(older)
    assert "no git repository" in check_running_release(None, older).reason


_ENTRY = text(
    """
    INSERT INTO core.blackboard_entries
        (worker_uuid, entry_type, phase, status, subject, payload, created_at)
    VALUES (:worker, 'report', 'execution', 'resolved', :subject,
            CAST(:payload AS jsonb), now() - make_interval(mins => :age))
    """
)
_PROPOSAL = text(
    """
    INSERT INTO core.autonomous_proposals (proposal_id, goal, status, actions)
    VALUES (:pid, 'an order', 'pending', '[]'::jsonb)
    """
)


@pytest.mark.integration
async def test_the_list_and_the_story_from_the_database(
    db_session: AsyncSession,
) -> None:
    solved, refused, unfinished, evaluation = (str(uuid4()) for _ in range(4))
    proposal_id, worker = str(uuid4()), str(uuid4())
    await db_session.execute(
        text(
            "INSERT INTO core.worker_registry"
            " (worker_uuid, worker_name, worker_class, phase)"
            " VALUES (:worker, 'order story test', 'Test', 'execution')"
        ),
        {"worker": worker},
    )

    async def post(run_id: str, name: str, age: int, **payload: Any) -> None:
        await db_session.execute(
            _ENTRY,
            {
                "worker": worker,
                "subject": name if "." in name else f"goal_run.{run_id}.{name}",
                "payload": json.dumps({"run_id": run_id, **payload}),
                "age": age,
            },
        )

    order_mode = {"mode": "create_proposal_only"}
    cost = {"usd": 0.05, "calls": 3, "unpriced": 0}
    await post(solved, "start", 40, goal="first", started_at="2027-01-01T10:00:00Z")
    await post(
        solved, "outcome", 39, ok=True, proposal_id=proposal_id, ai_cost=cost,
        **order_mode,
    )  # fmt: skip
    await post(solved, "elsewhere.noise", 38)
    await post(evaluation, "start", 30, goal="measured")
    await post(evaluation, "outcome", 29, ok=True, mode="evaluation")
    await post(refused, "start", 20, goal="second")
    await post(
        refused, "outcome", 19, ok=False, outcome="not_started",
        reason="daily_limit_reached", ai_cost=cost, tried={}, **order_mode,
    )  # fmt: skip
    await post(unfinished, "start", 10, goal="third")
    await post(unfinished, "advice", 9, no_advice="no advice: nobody to ask")
    await db_session.execute(_PROPOSAL, {"pid": proposal_id})
    await db_session.commit()

    service = OrderStoryService()
    orders = await service.list_orders(20, db_session)
    assert [(o["run_id"], o["order"], o["state"]) for o in orders] == [
        (unfinished, "third", "no outcome recorded"),
        (refused, "second", "not started"),
        (solved, "first", "waiting for approval"),
    ]
    assert orders[2]["proposal_id"] == proposal_id
    assert orders[2]["ai_cost"] == cost
    assert len(await service.list_orders(1, db_session)) == 1

    query = BlackboardQueryService()
    assert len(await query.fetch_entries_by_run_id(solved)) == 3
    assert len(await query.fetch_entries_by_run_id(solved, by_subject_only=True)) == 2

    story = await service.get_story(solved, db_session, None)
    assert story is not None
    assert story["state"] == "waiting for approval"
    assert story["proposal"]["value"]["proposal_id"] == proposal_id
    assert story["commit"]["status"] == "not yet"
    assert await service.get_story(evaluation, db_session, None) is None
    assert await service.get_story(str(uuid4()), db_session, None) is None
