"""Files that git deleted leave the index, however many they are."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from body.services.crawl_service import orchestrator as module
from will.workers.repo_crawler import _safety_stop_message


def _git(repo: Path, *args: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", *who, *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """300 documents; git deleted 150 of them."""
    docs = tmp_path / "docs"
    docs.mkdir()
    for i in range(300):
        (docs / f"{i:03}.md").write_text(f"# {i}", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "all")
    _git(tmp_path, "rm", "-q", *[f"docs/{i:03}.md" for i in range(150)])
    _git(tmp_path, "commit", "-q", "-m", "clean-up")
    return tmp_path


async def _crawl(
    repo: Path, monkeypatch: pytest.MonkeyPatch, known: list[str]
) -> tuple[dict[str, Any], set[str]]:
    removed: set[str] = set()

    async def _delete(paths: list[str]) -> int:
        removed.update(paths)
        return len(paths)

    service = AsyncMock()
    service.load_artifact_hashes.return_value = {
        path: module._sha256(repo / path) if (repo / path).exists() else "x"
        for path in known
    }
    service.delete_orphan_artifacts.side_effect = _delete
    service.purge_verdicts_for_removed_files.return_value = 0
    service.close_stale_crawl_runs.return_value = 0
    on_disk = {path: "doc" for path in (repo / "docs").glob("*.md")}
    monkeypatch.setattr(
        module, "_load_crawl_scopes_from_registry", lambda: ({}, {"doc": "core-docs"})
    )
    monkeypatch.setattr(module, "_resolve_file_artifact_types", lambda *_: on_disk)
    stats = await module.CrawlOrchestrator(service).run_crawl(repo)
    return stats, removed


ALL = [f"docs/{i:03}.md" for i in range(300)]


async def test_a_large_clean_up_does_not_stop_the_index(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stats, removed = await _crawl(repo, monkeypatch, ALL)
    assert removed == set(ALL[:150])
    assert stats["orphans_reaped"] == 150
    assert stats["coherence_guard"]["triggered"] is False


async def test_files_git_still_has_are_kept_and_named(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The walk missed them (a mount, a narrowed scope): the stop holds."""
    for i in range(150, 260):
        (repo / "docs" / f"{i:03}.md").rename(repo / f"{i:03}.hidden")
    monkeypatch.setattr(module, "_WALK_FRACTION_FLOOR", 0.1)
    monkeypatch.setattr(module, "_WALK_ABSOLUTE_FLOOR", 1)
    stats, removed = await _crawl(repo, monkeypatch, ALL)
    assert removed == set(ALL[:150])
    guard = stats["coherence_guard"]
    assert guard["triggered"] is True
    assert guard["proposed_reaps"] == 110
    message = _safety_stop_message(guard)
    assert "110 files" in message and "docs/150.md" in message


async def test_a_partial_walk_removes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(150, 290):
        (repo / "docs" / f"{i:03}.md").unlink()
    stats, removed = await _crawl(repo, monkeypatch, ALL)
    assert removed == set()
    assert "walk_too_small" in stats["coherence_guard"]["trigger"]
    assert "removed nothing" in _safety_stop_message(stats["coherence_guard"])


async def test_without_git_the_limits_decide_as_before(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _no_git(_root: Path) -> Any:
        raise RuntimeError("no git")

    monkeypatch.setattr(module, "GitService", _no_git)
    stats, removed = await _crawl(repo, monkeypatch, ALL)
    assert removed == set()
    assert stats["coherence_guard"]["triggered"] is True
