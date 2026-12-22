"""The second look settles a suspicion against the full texts (#1571).

CCC run 14af4a8e: 14 of 20 suspicions were false because the first pass saw
short excerpts. What matters here: no suspicion is called false unless the
evidence holds, every one keeps its reason, and the governor decides.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mind.coherence import second_look
from mind.coherence.checker import CoherenceChecker
from mind.coherence.checks.base import CoherenceCandidate
from mind.coherence.second_look import FALSE_ALARM, REAL, UNSURE, take_second_look
from shared.ai.prompt_model import PromptModel


_WORKER = "mandate:\n  phase: audit\n  purpose: The sensor runs the auditor.\n"
_PHASE = "purpose: >\n  Audit is the only phase that\n  determines compliance.\n"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "worker.yaml").write_text(_WORKER)
    (tmp_path / "phase.yaml").write_text(_PHASE)
    return tmp_path


def _candidate(relation: str = "SAMECONCERN", **extra: object) -> CoherenceCandidate:
    values = {
        "documents": ["phase.yaml", "worker.yaml"],
        "claim": "c",
        "rationale": "r",
    }
    return CoherenceCandidate(relation=relation, **{**values, **extra})


async def _look(
    repo: Path, answer: object, candidate: CoherenceCandidate | None = None
) -> tuple[second_look.Look, dict]:
    model = MagicMock()
    model.invoke = AsyncMock(return_value=json.dumps(answer))
    with patch.object(PromptModel, "load", return_value=model):
        look = await take_second_look(AsyncMock(), repo, candidate or _candidate())
    return look, model.invoke.await_args.kwargs["context"]


def _answer(verdict: str, *quotes: str, **extra: object) -> dict:
    return {"verdict": verdict, "reason": "because", "quotes": list(quotes), **extra}


async def test_the_judge_reads_the_whole_files(repo: Path) -> None:
    look, context = await _look(repo, _answer("false_alarm", "phase: audit\n  purpose"))
    assert look.verdict == FALSE_ALARM and look.reason == "because"
    assert "phase: audit" in context["documents_text"]
    assert "determines compliance" in context["documents_text"]


async def test_a_real_conflict_keeps_its_proof_and_fix(repo: Path) -> None:
    look, _ = await _look(
        repo,
        _answer(
            "real",
            "Audit is the only phase that determines compliance.",
            "The sensor runs the auditor.",
            suggested_fix="Change the worker.",
            needs_decision=True,
        ),
    )
    assert look.verdict == REAL and len(look.quotes) == 2
    assert look.suggested_fix == "Change the worker." and look.needs_decision


@pytest.mark.parametrize(
    "answer",
    [
        _answer("false_alarm", "This sentence is in neither of the files."),
        _answer("false_alarm"),
        _answer("false_alarm", "audit"),
        _answer("false_alarm", "phase: aud"),
        _answer("real", "The sensor runs the auditor."),
        _answer("real", "The sensor runs the auditor.", "sensor runs the auditor"),
        _answer("real", "The sensor runs the auditor.", "An invented second side."),
        {"verdict": "false_alarm", "quotes": ["The sensor runs the auditor."]},
        _answer("unsure"),
        _answer("probably fine", "The sensor runs the auditor."),
        [],
        "no json",
    ],
)
async def test_a_verdict_without_evidence_stays_with_the_governor(
    repo: Path, answer: object
) -> None:
    look, _ = await _look(repo, answer)
    assert look.verdict == UNSURE and look.reason


async def test_a_short_field_is_a_quote_when_it_is_a_whole_line(repo: Path) -> None:
    look, _ = await _look(repo, _answer("false_alarm", "phase: audit"))
    assert look.verdict == FALSE_ALARM


async def test_a_false_alarm_needs_two_readings_that_agree(repo: Path) -> None:
    clear = _answer("false_alarm", "phase: audit")
    doubt = {**_answer("unsure"), "reason": "it starts in 4.0"}
    model = MagicMock()
    model.invoke = AsyncMock(side_effect=[json.dumps(clear), json.dumps(doubt)])
    with patch.object(PromptModel, "load", return_value=model):
        look = await take_second_look(AsyncMock(), repo, _candidate())
    assert look.verdict == UNSURE
    assert "because" in look.reason and "it starts in 4.0" in look.reason
    assert "because" in model.invoke.await_args.kwargs["context"]["reading"]


async def test_a_section_with_a_requirement_in_capitals_is_never_cleared(
    repo: Path,
) -> None:
    answer = _answer("false_alarm", "The sensor runs the auditor.")
    for passage, verdict in (
        ("Sidecars MUST use the API.", UNSURE),
        ("A note is required when it changes.", FALSE_ALARM),
    ):
        candidate = _candidate(
            "ROW3_CITATION", documents=["worker.yaml"], excerpts=(passage,)
        )
        look, _ = await _look(repo, answer, candidate)
        assert look.verdict == verdict


async def test_a_check_the_judge_was_not_tried_on_goes_to_the_governor(
    repo: Path,
) -> None:
    cognitive = AsyncMock()
    look = await take_second_look(cognitive, repo, _candidate("VOCABULARY"))
    assert look.verdict == UNSURE
    cognitive.aget_client_for_role.assert_not_awaited()


async def test_a_quote_from_a_stale_passage_is_no_evidence(repo: Path) -> None:
    stale = "The sensor never ran the auditor at all."
    look, context = await _look(
        repo, _answer("false_alarm", stale), _candidate(excerpts=("", stale))
    )
    assert stale in context["documents_text"]
    assert look.verdict == UNSURE


async def test_a_text_not_shown_whole_cannot_clear_a_suspicion(repo: Path) -> None:
    (repo / "worker.yaml").write_text(_WORKER + "# x\n" * 100_000)
    look, _ = await _look(repo, _answer("false_alarm", "The sensor runs the auditor."))
    assert look.verdict == UNSURE and "too long" in look.reason


async def test_a_failed_call_or_missing_file_is_unsure(repo: Path) -> None:
    down = AsyncMock()
    down.aget_client_for_role.side_effect = RuntimeError("no key")
    look = await take_second_look(down, repo, _candidate())
    assert look.verdict == UNSURE and "no key" in look.reason

    gone = _candidate(documents=["phase.yaml", "gone.yaml"])
    look = await take_second_look(AsyncMock(), repo, gone)
    assert look.verdict == UNSURE and "gone.yaml" in look.reason


async def test_an_exact_check_needs_no_judge(repo: Path) -> None:
    cognitive = AsyncMock()
    exact = _candidate("DISPATCH_PARITY", documents=[".intent/rules/"])
    look = await take_second_look(cognitive, repo, exact)
    assert look.verdict == REAL
    cognitive.aget_client_for_role.assert_not_awaited()


async def test_an_adr_pair_brings_the_whole_record_once(repo: Path) -> None:
    record = (
        "## ADR-001\n\nThe merge MUST be the approval.\n\n"
        "## ADR-002\n\nEvery change needs a signature.\n\n"
        "## ADR-003\n\nA merge approves nothing; the promotion does.\n"
    )
    (repo / "DECISIONS.md").write_text(record)
    look, context = await _look(
        repo,
        _answer(
            "real",
            "The merge MUST be the approval.",
            "A merge approves nothing; the promotion does.",
        ),
        _candidate(
            documents=["DECISIONS.md", "DECISIONS.md"],
            excerpts=(
                "The merge MUST be the approval.",
                "Every change needs a signature.",
            ),
        ),
    )
    assert context["documents_text"].count("## ADR-003") == 1
    assert context["documents_text"].count("passage meant in DECISIONS.md") == 2
    assert look.verdict == REAL


async def test_the_second_look_only_advises() -> None:
    service = AsyncMock()
    checker = CoherenceChecker(AsyncMock(), service, Path("var/tmp"))
    checker._raised = [(v, _candidate()) for v in (FALSE_ALARM, REAL, UNSURE)]
    looks = [second_look.Look(v, f"why {v}") for v in (FALSE_ALARM, REAL, UNSURE)]
    manifest: list[dict] = []
    with patch.object(second_look, "take_second_look", AsyncMock(side_effect=looks)):
        await checker._second_look("run-1", manifest)

    # The record is all it writes: no triage, not even of a false alarm.
    assert [c[0] for c in service.method_calls] == ["update_manifest"]
    assert [e["verdict"] for e in manifest[0]["looks"]] == [FALSE_ALARM, REAL, UNSURE]
