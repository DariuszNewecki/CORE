"""The report says what was suspected, what was false and what is real (#1571)."""

from __future__ import annotations

from cli.logic.coherence_second_look import second_look_lines, second_look_summary


def _look(cid: str, verdict: str, **extra: object) -> dict:
    return {"candidate_id": cid, "verdict": verdict, "reason": f"why {cid}", **extra}


def _manifest(*looks: dict) -> list[dict]:
    return [{"domain": "_meta", "type": "second_look", "looks": list(looks)}]


def _candidate(cid: str) -> dict:
    return {
        "candidate_id": cid,
        "relation": "SAMECONCERN",
        "claim": f"claim {cid}",
        "triage_decision": "unreviewed",
    }


def test_every_suspicion_is_listed_in_its_group() -> None:
    manifest = _manifest(
        _look("a", "false_alarm"),
        _look(
            "b", "real", quotes=["Q1", "Q2"], suggested_fix="Fix b", needs_decision=True
        ),
        _look("c", "unsure"),
        _look("d", "something_new"),
    )
    assert second_look_summary(manifest) == (
        "I first suspected 4. After reading the full texts: "
        "1 look false, 1 look real, 2 I can't tell."
    )
    text = "\n".join(second_look_lines(manifest, [_candidate(c) for c in "abcd"]))
    real, rest = text.split("CAN'T TELL")
    unsure, false = rest.split("LOOKS FALSE")
    assert "claim b" in real and "Q1" in real and "Q2" in real
    assert "suggested fix: Fix b" in real and "needs your decision" in real
    assert "claim c" in unsure and "claim d" in unsure
    assert "nothing is dismissed" in real
    assert "claim a" in false and "why a" in false


def test_a_run_without_a_second_look_prints_nothing() -> None:
    assert second_look_summary([]) == ""
    assert second_look_lines([{"domain": "adr", "path": "x"}], []) == []
