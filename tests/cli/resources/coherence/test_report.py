# tests/cli/resources/coherence/test_report.py
"""CCC run 14af4a8e (2026-12-22): the report cut every claim at 80 characters
and showed neither the documents nor the rationale, so no candidate could be
triaged from it."""

from __future__ import annotations

import io

import pytest
from rich.console import Console

from cli.resources.coherence import report


_CLAIM = "The rule bans [every] UPDATE, " + "and so on, " * 20 + "to the last word."


def _candidate(decision: str) -> dict:
    return {
        "candidate_id": f"id-{decision}",
        "relation": "SAMECONCERN",
        "documents": [".intent/rules/a.json", ".specs/DECISIONS.md"],
        "claim": _CLAIM,
        "rationale": "Why it matters.",
        "triage_decision": decision,
    }


def _render(monkeypatch: pytest.MonkeyPatch, candidates: list[dict]) -> str:
    out = io.StringIO()
    monkeypatch.setattr(report, "console", Console(file=out, width=80))
    report._render_unreviewed(candidates)
    return out.getvalue()


def test_an_unreviewed_candidate_is_shown_in_full(monkeypatch) -> None:
    text = _render(monkeypatch, [_candidate("unreviewed")])
    assert "id-unreviewed" in text
    assert _CLAIM in text
    assert ".intent/rules/a.json" in text and ".specs/DECISIONS.md" in text
    assert "Why it matters." in text


def test_a_triaged_candidate_stays_in_the_table_only(monkeypatch) -> None:
    decided = [_candidate(d) for d in ("confirmed", "dismissed", "deferred")]
    assert _render(monkeypatch, decided) == ""
