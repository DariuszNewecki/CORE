# tests/cli/resources/runtime/test_runtime_status.py
"""`core-admin runtime status`: one screen, unreachable sources shown as such."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

import cli.resources.runtime.status as status_mod
from cli.resources.runtime import app


def _answers(monkeypatch: pytest.MonkeyPatch, by_suffix: dict[str, object]) -> None:
    async def _get(client, url):
        for suffix, value in by_suffix.items():
            if suffix in url:
                return value
        return None

    monkeypatch.setattr(status_mod, "_get", _get)


def test_shows_the_last_merge_and_what_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    status = tmp_path / "status.json"
    status.write_text(
        json.dumps(
            {
                "live": "c" * 40,
                "main_head": "c" * 40,
                "state": "idle",
                "last": {"sha": "c" * 40, "result": "live"},
            }
        )
    )
    _answers(
        monkeypatch,
        {
            "/pulls": [{"number": 7, "title": "One-line fix"}],
            "/v1/waiting": {
                "counts": {"finding": 19, "proposal": 31, "order": 0, "promotion": 0},
                "sources": [
                    {"kind": "finding", "readable": True, "reason": None},
                    {"kind": "promotion", "readable": False, "reason": "too old"},
                ],
            },
            "/v1/lane": {"findings": [{"subject": "an.alarm"}]},
        },
    )
    result = CliRunner().invoke(app, ["status", "--status-file", str(status)])
    assert result.exit_code == 0, result.output
    assert "cccccccccccc live" in result.output
    assert "#7 One-line fix" in result.output
    lines = {
        cells[1].strip(): cells[2].strip()
        for line in result.output.splitlines()
        if len(cells := line.split("│")) > 3
    }
    assert lines["findings waiting for you"] == "19"
    assert lines["proposals waiting for you"] == "31"
    assert lines["orders waiting for you"] == "0"
    assert lines["promotions waiting for you"] == "unavailable: too old"
    assert "an.alarm (only for you)" in result.output


def test_unreachable_sources_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answers(monkeypatch, {})
    result = CliRunner().invoke(
        app, ["status", "--status-file", str(tmp_path / "missing.json")]
    )
    assert result.exit_code == 0, result.output
    assert "no status file" in result.output
    assert result.output.count("unavailable") == 6  # PRs, 4 kinds, thesis


def test_shows_the_thesis_line_and_what_broke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answers(
        monkeypatch,
        {
            "/v1/thesis": {
                "line": "thesis 2026-10-14: unverified writes 1",
                "breaches": [{"measure": "unverified_writes", "message": "x"}],
                "unavailable": [],
            }
        },
    )
    result = CliRunner().invoke(
        app, ["status", "--status-file", str(tmp_path / "missing.json")]
    )
    assert result.exit_code == 0, result.output
    flat = " ".join(result.output.split())
    assert "thesis 2026-10-14" in flat
    assert "BROKEN: unverified_writes" in flat.replace("│ ", "").replace(" │", "")
