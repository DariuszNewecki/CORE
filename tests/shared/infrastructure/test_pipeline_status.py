"""What core-pipeline's status file says waits for approval."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from shared.infrastructure.pipeline_status import promotions_waiting


NOW = datetime(2027, 1, 2, 12, tzinfo=UTC)
SHA = "a" * 40


def _read(tmp_path: Path, minutes_ago: int = 1, **status: Any) -> Any:
    path = tmp_path / "status.json"
    at = (NOW - timedelta(minutes=minutes_ago)).isoformat()
    path.write_text(json.dumps({"at": at, **status}))
    return promotions_waiting(path, NOW)


def test_a_promotion_waits(tmp_path: Path) -> None:
    found = _read(tmp_path, state="waiting for approval", waiting_on=[SHA])
    assert (found.commits, found.problem, found.note) == ((SHA,), None, None)


@pytest.mark.parametrize(
    "status",
    [
        {"state": "idle"},
        {"state": "deploying", "deploying": SHA},
        {"state": "waiting for CI", "waiting_on": SHA},
        {"state": "retrying", "waiting_on": SHA, "minutes_ago": -9},
    ],
)
def test_nothing_waits_for_approval(tmp_path: Path, status: dict[str, Any]) -> None:
    found = _read(tmp_path, **status)
    assert (found.commits, found.problem) == ((), None)


@pytest.mark.parametrize(
    "status",
    [
        {"state": "error", "error": "GitHub"},
        {"state": "rate limited"},
        {"state": "something new"},
        {"state": "waiting for approval"},
        {"state": "waiting for approval", "waiting_on": [SHA], "minutes_ago": 16},
        {"state": "idle", "minutes_ago": 16},
        {},
    ],
)
def test_it_does_not_tell(tmp_path: Path, status: dict[str, Any]) -> None:
    found = _read(tmp_path, **status)
    assert found.commits == ()
    assert found.problem


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"at": 3, "state": "idle"}'])
def test_a_damaged_file(tmp_path: Path, text: str) -> None:
    path = tmp_path / "status.json"
    path.write_text(text)
    assert promotions_waiting(path, NOW).problem


def test_a_missing_file_is_a_problem_only_where_core_pipeline_is(
    tmp_path: Path,
) -> None:
    assert promotions_waiting(tmp_path / "status.json", NOW).problem
    without = promotions_waiting(tmp_path / "none" / "status.json", NOW)
    assert without.problem is None
    assert "no core-pipeline" in str(without.note)
