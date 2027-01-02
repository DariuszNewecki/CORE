"""The prompt alarm on an installed release, on a real git history and database."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import text

from body.services.service_registry import service_registry
from shared.infrastructure import bundled_prompts
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.git_service import GitService
from will.workers import prompt_drift_sensor as module


NAME = "writer"
SUBJECT = f"prompt::drift::{NAME}"
UNREADABLE = "prompt::release_unreadable"


def _git(repo: Path, *args: str) -> str:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    return subprocess.run(
        ["git", *who, *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


class Installation:
    """A clone that follows main, and a release made from one of its commits."""

    def __init__(self, base: Path) -> None:
        self.repo = base / "repo"
        self.source = self.repo / "src" / "shared" / "_prompts"
        self.release = base / "release" / "_prompts"
        self.identity = base / "core-release.json"
        config = self.repo / ".intent" / "enforcement" / "config"
        config.mkdir(parents=True)
        (config / "governance_paths.yaml").write_text(
            'prompts:\n  root: "src/shared/_prompts"\n', encoding="utf-8"
        )
        _git(self.repo, "init", "-q")
        self.merge("one")
        self.promote()

    def merge(self, system: str) -> None:
        folder = self.source / NAME
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "model.yaml").write_text("id: writer\n", encoding="utf-8")
        (folder / "system.txt").write_text(system, encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", system)

    def promote(self) -> None:
        shutil.rmtree(self.release, ignore_errors=True)
        shutil.copytree(self.source, self.release)
        self.identify(_git(self.repo, "rev-parse", "HEAD"))

    def identify(self, sha: str) -> None:
        self.identity.write_text(
            json.dumps({"sha": sha, "wheel_sha256": "a" * 64}), encoding="utf-8"
        )

    def sensor(self) -> Any:
        sensor = module.PromptDriftSensor(
            SimpleNamespace(git_service=GitService(self.repo))
        )
        sensor._load_governed_prompts = lambda: [{"name": NAME, "anchors": ["A"]}]
        return sensor


@pytest.fixture
def core(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Installation:
    made = Installation(tmp_path)
    monkeypatch.setattr(bundled_prompts, "bundled_prompts_root", lambda: made.release)
    monkeypatch.setattr(
        "shared.infrastructure.code_identity.release_metadata_path",
        lambda: made.identity,
    )
    monkeypatch.setattr(module, "release_metadata_path", lambda: made.identity)
    return made


def test_merged_text_is_not_a_difference(core: Installation) -> None:
    core.merge("two")
    _, changed = core.sensor()._changed_since_release([NAME])
    assert changed == {NAME: []}


def test_another_text_in_use_is_a_difference(core: Installation) -> None:
    (core.release / NAME / "system.txt").write_text("changed by hand")
    (core.release / NAME / "examples.json").write_text("[]")
    _, changed = core.sensor()._changed_since_release([NAME])
    assert changed == {NAME: ["examples.json", "system.txt"]}


@pytest.mark.parametrize("sha", ["f" * 40, "not a commit"])
def test_an_unreadable_release_is_never_the_same(core: Installation, sha: str) -> None:
    core.identify(sha)
    with pytest.raises((RuntimeError, ValueError)):
        core.sensor()._changed_since_release([NAME])


# --- on the database --------------------------------------------------------


@pytest.fixture
async def board(core: Installation) -> Installation:
    service_registry.prime(get_session)
    async with get_session() as session:
        await session.execute(
            text(
                "INSERT INTO core.worker_registry"
                " (worker_uuid, worker_name, worker_class, phase)"
                " VALUES (:w, 'prompt test', 'sensing', 'audit')"
                " ON CONFLICT (worker_uuid) DO NOTHING"
            ),
            {"w": str(uuid.UUID(str(core.sensor()._worker_uuid)))},
        )
        await session.commit()
    return core


async def _alarms() -> dict[str, list[str]]:
    """subject -> status of each row, for every prompt alarm."""
    async with get_session() as session:
        rows = await session.execute(
            text(
                "SELECT subject, status FROM core.blackboard_entries"
                " WHERE entry_type = 'finding' AND subject LIKE 'prompt::%'"
            )
        )
        found: dict[str, list[str]] = {}
        for subject, status in rows:
            found.setdefault(subject, []).append(status)
        return found


@pytest.mark.integration
async def test_merge_and_promotion_give_no_alarm(board: Installation) -> None:
    await board.sensor().run()
    board.merge("two")
    await board.sensor().run()
    board.promote()
    await board.sensor().run()
    assert await _alarms() == {}


@pytest.mark.integration
async def test_an_open_alarm_closes_when_the_release_has_the_text(
    board: Installation,
) -> None:
    await board.sensor().post_finding(
        subject=SUBJECT, payload={"prompt_name": NAME}, resolution_mechanism="human"
    )
    await board.sensor().run()
    assert await _alarms() == {SUBJECT: ["resolved"]}
    async with get_session() as session:
        reason = await session.scalar(
            text(
                "SELECT payload->'resolution'->>'reason' FROM core.blackboard_entries"
                " WHERE subject = :s"
            ),
            {"s": SUBJECT},
        )
    assert "approved with its promotion" in reason


@pytest.mark.integration
async def test_a_different_text_in_use_is_one_alarm_that_stays(
    board: Installation,
) -> None:
    (board.release / NAME / "system.txt").write_text("changed by hand")
    await board.sensor().run()
    await board.sensor().run()
    assert await _alarms() == {SUBJECT: ["open"]}


@pytest.mark.integration
async def test_an_unreadable_release_keeps_the_alarm_and_says_so(
    board: Installation,
) -> None:
    (board.release / NAME / "system.txt").write_text("changed by hand")
    await board.sensor().run()
    board.promote()
    readable = board.identity.read_text(encoding="utf-8")
    board.identify("f" * 40)
    await board.sensor().run()
    assert await _alarms() == {SUBJECT: ["open"], UNREADABLE: ["open"]}
    board.identity.write_text(readable, encoding="utf-8")
    await board.sensor().run()
    assert await _alarms() == {SUBJECT: ["resolved"], UNREADABLE: ["resolved"]}
