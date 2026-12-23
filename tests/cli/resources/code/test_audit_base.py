"""#1640: `code audit --offline --base` lists loosened rules in every format
and never moves the verdict or the exit code."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import typer

from cli.resources.code.audit import _run_offline_audit


FORMATS = ["text", "json", "github-annotations", "codeclimate"]
LOWERED = {
    "category": "enforcement_changed",
    "path": ".intent/rules/r.json",
    "message": "rule r.one: blocking -> reporting [src/a.py] (WEAKENING)",
    "weakening": True,
}


def _loosened(kind: str) -> dict:
    return {
        "base": "main",
        "base_commit": None if kind == "not compared" else "a" * 40,
        "compared": kind != "not compared",
        "reason": "one commit only" if kind == "not compared" else None,
        "rules": [LOWERED] if kind == "loosened" else [],
    }


async def _audit(tmp_path: Path, fmt: str, verdict: str, loosened: dict | None) -> int:
    result = {
        "verdict": verdict,
        "passed": verdict == "PASS",
        "stats": {},
        "findings": [],
        "skipped_rules": [],
        "duration_sec": 0.1,
    }
    if verdict == "ERROR":
        result["error"] = "no rule can run"
    module = "cli.resources.code.audit"
    with (
        patch(f"{module}.get_intent_repository", return_value=MagicMock()),
        patch(f"{module}.get_repo_root", return_value=tmp_path),
        patch(f"{module}.run_stateless_audit", new=AsyncMock(return_value=result)),
        patch(f"{module}.loosened_rules", return_value=loosened),
        pytest.raises(typer.Exit) as stop,
    ):
        await _run_offline_audit(
            files=[],
            min_severity_str="high",
            output_format=fmt,
            base="main" if loosened else None,
        )
    return stop.value.exit_code


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("verdict", ["PASS", "DEGRADED", "FAIL", "ERROR"])
async def test_same_exit_and_always_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fmt: str, verdict: str
) -> None:
    without = await _audit(tmp_path, fmt, verdict, None)
    assert "oosened" not in capsys.readouterr().out
    expected = {
        "loosened": LOWERED["message"],
        "none": "Loosened rules: none, compared with main (aaaaaaaaaaaa).",
        "not compared": "Loosened rules: not compared with main: one commit only",
    }
    for kind, text in expected.items():
        assert await _audit(tmp_path, fmt, verdict, _loosened(kind)) == without
        out = capsys.readouterr().out
        if fmt == "json":
            payload = json.loads(out)
            assert payload["verdict"] == verdict
            assert payload["loosened_rules"] == _loosened(kind)
        else:
            assert text in out
            assert ("Loosened rules: none" in out) == (kind == "none")


async def test_annotation_is_a_warning_on_the_file_never_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    await _audit(tmp_path, "github-annotations", "PASS", _loosened("loosened"))
    out = capsys.readouterr().out
    assert "::warning file=.intent/rules/r.json,line=1,title=Rule loosened::" in out
    assert "::error" not in out


def test_names_from_the_repository_cannot_start_a_workflow_command() -> None:
    from cli.utils.annotation_formatter import format_loosened

    hostile = {**LOWERED, "message": "rule x\n::error::boo", "path": "a,b:c\n.json"}
    out = format_loosened(
        {"loosened_rules": {**_loosened("loosened"), "rules": [hostile]}}
    )
    assert all(
        line.startswith(("::notice ", "::warning ")) for line in out.splitlines()
    )
    assert "file=a%2Cb%3Ac .json,line=1" in out
