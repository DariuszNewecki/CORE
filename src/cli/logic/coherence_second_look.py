# src/cli/logic/coherence_second_look.py

"""
What the second look of a coherence run found, in plain words.

The run manifest records one verdict per suspicion (a ``_meta`` entry, ``type:
second_look``; ADR-067, governor decision 2026-12-22). `coherence check` prints
the summary, `coherence report` the three lists: every suspicion is in one of
them. It is advice: every suspicion waits for the governor's triage.
"""

from __future__ import annotations

from typing import Any


__all__ = ["second_look_lines", "second_look_summary"]


_ADVICE = (
    "This is advice; nothing is dismissed. In its trial (2026-12-22) 5 of the 30 "
    "that looked false were real."
)


def _looks(manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return next(
        (
            entry.get("looks") or []
            for entry in manifest
            if entry.get("domain") == "_meta" and entry.get("type") == "second_look"
        ),
        [],
    )


def _groups(looks: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {
        "real": [],
        "unsure": [],
        "false_alarm": [],
    }
    for look in looks:
        # A verdict this version does not know is not settled.
        groups.get(str(look.get("verdict")), groups["unsure"]).append(look)
    return groups


# ID: de27954e-e173-41b2-adea-768a6000059d
def second_look_summary(manifest: list[dict[str, Any]]) -> str:
    """One sentence with the counts; empty when the run had no second look."""
    looks = _looks(manifest)
    if not looks:
        return ""
    groups = _groups(looks)
    return (
        f"I first suspected {len(looks)}. After reading the full texts: "
        f"{len(groups['false_alarm'])} look false, {len(groups['real'])} look real, "
        f"{len(groups['unsure'])} I can't tell."
    )


# ID: d24cf5cd-d867-4ce0-8cab-b8f88244774a
def second_look_lines(
    manifest: list[dict[str, Any]], candidates: list[dict[str, Any]]
) -> list[str]:
    """The summary and the three lists; empty when there was no second look."""
    looks = _looks(manifest)
    if not looks:
        return []
    by_id = {c["candidate_id"]: c for c in candidates}
    groups = _groups(looks)
    lines = ["", second_look_summary(manifest), _ADVICE]
    for verdict, title in (
        ("real", "LOOKS REAL: the proof and a suggested fix"),
        ("unsure", "CAN'T TELL: yours to decide"),
        ("false_alarm", "LOOKS FALSE: with why; check before you dismiss"),
    ):
        if groups[verdict]:
            lines += ["", f"{title} ({len(groups[verdict])})"]
        for look in groups[verdict]:
            lines += _entry(verdict, look, by_id.get(look.get("candidate_id")) or {})
    lines += [
        "",
        "To decide one: core-admin coherence triage <id> confirmed|dismissed "
        "--note '<why>'",
    ]
    return lines


def _entry(verdict: str, look: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    lines = [
        "",
        f"{look.get('candidate_id')} {candidate.get('relation', '')} "
        f"[triage: {candidate.get('triage_decision', 'unknown')}]",
        f"  suspected: {candidate.get('claim', '')}",
        f"  why: {look.get('reason', '')}",
    ]
    lines += [f"  quote: {quote}" for quote in look.get("quotes") or []]
    if verdict == "real" and look.get("suggested_fix"):
        lines.append(f"  suggested fix: {look['suggested_fix']}")
    if verdict == "real" and look.get("needs_decision"):
        lines.append("  needs your decision first: which side is right")
    return lines
