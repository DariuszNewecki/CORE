# tests/will/autonomy/test_order_advice.py
"""The advice before an order: facts, one AI call, the governor's answer."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from body.services.order_evidence import Evidence
from shared.infrastructure.llm.spend_meter import measure_spend, record_call
from will.autonomy import order_advice
from will.autonomy.order_advice import (
    AskGovernor,
    OrderAdvice,
    get_advice,
    governor_decides,
    read_answer,
)


ANSWER = """WHY: The file is longer than the rule allows.
TRUE: Confirmed in the rule.
HAVE IT OR CLASH: No.
USE AND IMPACT: Nobody.
OTHER WAY: Remove it.
SOLVED: The audit is quiet.
OUTCOME: advise_against. Removing it solves the same problem.
"""
_FACTS = ["src/a.py: no code uses this file"]

# Word for word the question that was tested.
QUESTION = """You receive a request to change CORE. Do not plan it and do not write code.

A request has two parts: a problem and a proposed solution. Judge the problem
first. The proposed solution is only one option, even when the request presents
it as decided.

Use only the text below. For every fact, name the file or the part of the
request it comes from. If something is missing, write "not stated" or
"I could not see this". Never make up a reason.

1. WHY: What is the problem, without mentioning the solution?
   Who or what says so? What happens if we do nothing?
2. TRUE: Which facts does the request depend on?
   Which can you confirm in the text below, and which are only claimed?
3. HAVE IT OR CLASH: Does CORE already do this, fully or partly?
   Does it contradict a feature, a rule, a requirement or an earlier decision?
4. USE AND IMPACT: Who or what will use the result?
   What else depends on the parts that change?
5. OTHER WAY: What other ways are there to solve the problem? Consider a
   smaller change, removing the cause, removing the part itself, and doing
   nothing. Compare them with the proposed solution. If the proposed solution
   is the best one, say so and why.
6. SOLVED: How will we know the problem is gone, whichever way we choose?
   Give one or two checks that would fail today.

Then choose one outcome:
- go: the problem is real, the proposed solution is the best way you can see,
  and nothing important is open
- ask: the governor must decide or answer something first; write that one
  question, with the options if there are any
- advise_against: do not build it as written; say why, and what instead

Something you could not see is a reason to ask only if the answer could change
the outcome. Do not raise unlikely cases.

Answer in plain English, at most 400 words. Use one line where a question is
clear. Use the headings WHY, TRUE, HAVE IT OR CLASH, USE AND IMPACT, OTHER WAY,
SOLVED, OUTCOME.
"""


class StandInAI:
    """Answers, or fails, once; keeps the prompt."""

    served_model = "model-that-answered"

    def __init__(self, answer: str | Exception, price: str | None = "0.05") -> None:
        self.answer, self.price = answer, price
        self.prompts: list[str] = []

    async def make_request_with_system_async(self, *, prompt: str, **_: Any) -> str:
        self.prompts.append(prompt)
        record_call(None if self.price is None else Decimal(self.price))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def context(ai: Any) -> SimpleNamespace:
    get = AsyncMock(side_effect=ai if isinstance(ai, Exception) else None)
    get.return_value = ai
    return SimpleNamespace(
        git_service=SimpleNamespace(repo_path="/repo"),
        cognitive_service=SimpleNamespace(aget_client_for_role=get),
    )


def _found(_repo: Path, _order: str) -> tuple[list[str], Evidence]:
    return _FACTS, Evidence(text="the {evidence}", left_out=["big.py"])


@pytest.fixture(autouse=True)
def _lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(order_advice, "_look_up", _found)


async def _advice(ai: Any) -> OrderAdvice:
    with measure_spend() as spend:
        return await get_advice(context(ai), "Split {a}", spend)


async def test_the_ai_gets_the_question_word_for_word_the_order_and_the_facts() -> None:
    ai = StandInAI(ANSWER)
    ctx = context(ai)
    with measure_spend() as spend:
        advice = await get_advice(ctx, "Split {a}", spend)

    (prompt,) = ai.prompts
    assert prompt.startswith(QUESTION)
    places = [prompt.index(t) for t in ("Split {a}", _FACTS[0], "the {evidence}")]
    assert places == sorted(places)
    ctx.cognitive_service.aget_client_for_role.assert_awaited_once_with(
        "Planner", high_reasoning=True
    )
    assert advice.model == "model-that-answered"
    assert advice.usd == spend.usd == Decimal("0.05")
    assert advice.facts == _FACTS


@pytest.mark.parametrize(
    ("ai", "reason"),
    [
        (RuntimeError("no such role"), "no model"),
        (StandInAI(httpx.ReadTimeout("slow")), "did not answer in time"),
        (StandInAI(RuntimeError("500")), "the AI call failed"),
        (StandInAI("  "), "gave no answer"),
        (StandInAI(ANSWER, price=None), "price of model-that-answered is not known"),
    ],
)
async def test_a_failed_advice_keeps_the_facts_and_still_asks(
    ai: Any, reason: str
) -> None:
    seen: list[OrderAdvice] = []

    async def ask(advice: OrderAdvice) -> str:
        seen.append(advice)
        return "go"

    stop, _ = await _decide(ai, ask)
    assert stop is None
    assert seen[0].facts == _FACTS
    assert seen[0].answer is None
    assert reason in seen[0].failure


async def test_a_failed_look_up_is_no_fact_and_spends_nothing(monkeypatch) -> None:
    monkeypatch.setattr(order_advice, "_look_up", MagicMock(side_effect=OSError("x")))
    ai = StandInAI(ANSWER)
    advice = await _advice(ai)
    assert advice.facts == ["could not check: OSError: x"]
    assert advice.failure and ai.prompts == []


async def _decide(ai: Any, ask: AskGovernor | None) -> tuple[Any, dict[str, Any]]:
    posted: dict[str, Any] = {}

    async def post(subject: str, payload: dict[str, Any]) -> None:
        posted[subject] = payload

    poster = MagicMock(post_report=post)
    with measure_spend() as spend:
        stop = await governor_decides(poster, "r", context(ai), "Split", ask, spend)
    return stop, posted


@pytest.mark.parametrize(
    ("outcome", "answer", "reason"),
    [
        ("advise_against", "go", None),
        ("go", "no", "declined_by_governor"),
        ("go", None, "no_answer_from_governor"),
        ("go", "yes", "no_answer_from_governor"),
    ],
)
async def test_the_governor_decides_and_the_advice_does_not(
    outcome: str, answer: str | None, reason: str | None
) -> None:
    text = ANSWER.replace("advise_against", outcome)
    stop, posted = await _decide(StandInAI(text), AsyncMock(return_value=answer))

    assert (stop.reason if stop else None) == reason
    advice = posted["goal_run.r.advice"]
    assert advice["facts"] == _FACTS
    assert advice["answer"] == text.strip()
    assert advice["outcome"] == outcome.replace("_", " ")
    assert advice["model"] == "model-that-answered"
    assert advice["usd"] == 0.05
    assert advice["left_out"] == ["big.py"]
    recorded = posted["goal_run.r.governor_answer"]
    assert recorded["answer"] == (answer if answer in ("go", "no") else "no answer")
    assert recorded["answered_at"]


async def test_the_advice_is_recorded_before_the_question() -> None:
    order: list[str] = []
    poster = MagicMock(post_report=AsyncMock(side_effect=lambda s, _p: order.append(s)))
    ask = AsyncMock(side_effect=lambda _a: order.append("asked"))
    with measure_spend() as spend:
        await governor_decides(poster, "r", context(StandInAI(ANSWER)), "x", ask, spend)
    assert order == ["goal_run.r.advice", "asked", "goal_run.r.governor_answer"]


async def test_a_question_that_breaks_off_is_no_answer() -> None:
    stop, posted = await _decide(
        StandInAI(ANSWER), AsyncMock(side_effect=OSError("gone"))
    )
    assert stop.reason == "no_answer_from_governor"
    assert "gone" in posted["goal_run.r.governor_answer"]["detail"]


async def test_nobody_to_ask_makes_no_ai_call_and_goes_on() -> None:
    ai = StandInAI(ANSWER)
    stop, posted = await _decide(ai, None)
    assert stop is None and ai.prompts == []
    assert posted == {
        "goal_run.r.advice": {
            "run_id": "r",
            "no_advice": "no advice: nobody to ask",
        }
    }


@pytest.mark.parametrize(
    ("written", "outcome"),
    [
        ("OUTCOME: go", "go"),
        ("**OUTCOME:** **go**\nAll is clear.", "go"),
        ("## OUTCOME\n\n`advise_against` because it is used.", "advise against"),
        ("7. OUTCOME - ask: A or B?", "ask"),
    ],
)
def test_an_answer_is_read_by_its_headings(written: str, outcome: str) -> None:
    summary = read_answer(ANSWER.split("OUTCOME")[0] + written)
    assert summary is not None and summary.outcome == outcome
    assert summary.problem == "The file is longer than the rule allows."


@pytest.mark.parametrize(
    "answer",
    [
        "Just do it.",
        ANSWER.replace("SOLVED: ", ""),
        ANSWER.replace("advise_against.", "go or ask"),
        ANSWER.replace("advise_against.", "go/ask"),
        ANSWER.replace("advise_against.", "go, but only after a decision"),
        ANSWER.replace("advise_against.", "I am not sure:"),
        ANSWER + "\nOUTCOME: go",
    ],
)
def test_an_answer_without_one_clear_outcome_is_not_read(answer: str) -> None:
    assert read_answer(answer) is None


def test_the_parts_come_from_the_answer() -> None:
    against = read_answer(ANSWER)
    assert against is not None
    assert against.why == "Removing it solves the same problem."
    assert against.question == "none"
    asks = read_answer(ANSWER.replace("advise_against. ", "ask: A or B? "))
    assert asks is not None and asks.question.startswith("A or B?")


@pytest.mark.parametrize(
    ("outcome", "why"),
    [
        ("go", "no separate reason given"),
        ("go: small and safe", "small and safe"),
        ("advise_against", "not stated"),
    ],
)
def test_a_go_without_a_reason_says_so_plainly(outcome: str, why: str) -> None:
    summary = read_answer(f"{ANSWER.split('OUTCOME')[0]}OUTCOME: {outcome}")
    assert summary is not None
    assert summary.why == why


@pytest.mark.parametrize("label", ["Problem: ", "**Problem:** ", "The problem: "])
def test_the_problem_is_shown_without_its_own_label(label: str) -> None:
    head, rest = ANSWER.split("TRUE", 1)
    before = read_answer(ANSWER)
    body = f"WHY: {label}A path is missed. A second problem: it is silent.\nTRUE"
    summary = read_answer(head.split("WHY")[0] + body + rest)
    assert before is not None and summary is not None
    assert summary.problem == "A path is missed. A second problem: it is silent."


async def test_the_real_look_up_runs_beside_the_event_loop(monkeypatch) -> None:
    import threading

    threads: list[Any] = []

    def look(_repo: Path, _order: str) -> tuple[list[str], Evidence]:
        threads.append(threading.current_thread())
        return _FACTS, Evidence(text="")

    monkeypatch.setattr(order_advice, "_look_up", look)
    with patch.object(order_advice, "_ask_ai", AsyncMock(return_value=(None, "", "x"))):
        await _advice(StandInAI(ANSWER))
    assert threads[0] is not threading.main_thread()
