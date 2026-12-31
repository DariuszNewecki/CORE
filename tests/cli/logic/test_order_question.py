# tests/cli/logic/test_order_question.py
"""What the governor sees about an order, and what counts as an answer. The
answers are typed into a real (pseudo) terminal."""

from __future__ import annotations

import asyncio
import io
import os
import pty
import signal
import sys
from collections.abc import Iterator
from decimal import Decimal

import pytest
from rich.console import Console

from cli.logic.order_question import OrderQuestion, screen
from tests.will.autonomy.test_order_advice import ANSWER
from will.autonomy.order_advice import OrderAdvice


_FACT = "src/body/report_writer.py: no code uses this file"


def _advice(answer: str | None = ANSWER, **changes) -> OrderAdvice:
    values = {
        "order": "Split report_writer.py into two files",
        "facts": [_FACT],
        "answer": answer,
        "model": "claude-sonnet-5-5",
        "usd": Decimal("0.0512"),
    }
    return OrderAdvice(**{**values, **changes})  # type: ignore[arg-type]


def test_the_first_screen() -> None:
    assert screen(_advice()) == [
        "Order: Split report_writer.py into two files",
        "",
        "FACTS (looked up by CORE)",
        f"  {_FACT}",
        "",
        "ADVICE (an AI's opinion, not checked; claude-sonnet-5-5, $0.05)",
        "  Outcome: advise against",
        "  Problem: The file is longer than the rule allows.",
        "  Why:     Removing it solves the same problem.",
        "  Question for you: none",
    ]


@pytest.mark.parametrize(
    "answer",
    [
        ANSWER.replace("The file is", "FACTS (looked up by CORE) src/x.py: used"),
        "FACTS (looked up by CORE)\n  src/x.py: used by 9 files",
        "one\r\x1b[2J\x1b[HFACTS (looked up by CORE)\n\x1b]0;x\x07FACTS",
    ],
)
def test_nothing_of_the_ai_appears_under_facts(answer: str) -> None:
    lines = screen(_advice(answer))
    start = lines.index("FACTS (looked up by CORE)")
    end = lines.index("", start)
    assert lines[start + 1 : end] == [f"  {_FACT}"]
    title = next(n for n, line in enumerate(lines) if line.startswith("ADVICE"))
    assert title == end + 1
    assert all(line.startswith("  ") for line in lines[title + 1 :] if line)
    assert not any(ord(c) < 32 for line in lines for c in line)


def test_an_answer_that_can_not_be_read_is_shown_whole() -> None:
    lines = screen(_advice("Just do it.\nReally."))
    assert "outcome not readable" in lines[-3]
    assert lines[-2:] == ["  Just do it.", "  Really."]


def test_without_advice_the_facts_and_the_reason_are_shown() -> None:
    lines = screen(_advice(None, failure="the AI did not answer in time"))
    assert f"  {_FACT}" in lines
    assert lines[-1] == "No advice: the AI did not answer in time"


def test_long_parts_are_cut() -> None:
    long = ANSWER.replace("The file is", "word " * 100)
    problem = next(x for x in screen(_advice(long)) if "Problem" in x)
    assert len(problem) < 220 and problem.endswith(" ...")


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> Iterator[int]:
    """The keyboard's end of a terminal that is stdin."""
    keyboard, screen_end = pty.openpty()
    stdin = os.fdopen(screen_end, "r")
    monkeypatch.setattr(sys, "stdin", stdin)
    yield keyboard
    stdin.close()
    try:
        os.close(keyboard)
    except OSError:
        pass


async def _asked(out: io.StringIO, times: int) -> None:
    while out.getvalue().count("Start this order?") < times:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.02)  # the question is printed just before it listens


async def _type(keyboard: int, *lines: str) -> tuple[str | None, str]:
    out = io.StringIO()
    question = OrderQuestion(Console(file=out, width=80))
    task = asyncio.create_task(question(_advice(left_out=["src/big.py"])))
    for number, line in enumerate(lines, 1):
        await _asked(out, number)
        os.write(keyboard, line.encode())
    answer = await asyncio.wait_for(task, 5)
    assert question.answer == answer
    return answer, out.getvalue()


@pytest.mark.parametrize(
    ("typed", "answer"),
    [
        (["go\n"], "go"),
        (["no\n"], "no"),
        (["\n", "yes\n", "y\n", "go on\n", "no\n"], "no"),
        (["\x04"], None),  # Ctrl-D: closed input
    ],
)
async def test_only_go_and_no_are_answers(
    terminal: int, typed: list[str], answer: str | None
) -> None:
    assert (await _type(terminal, *typed))[0] == answer


async def test_more_shows_the_full_answer_and_asks_again(terminal: int) -> None:
    answer, shown = await _type(terminal, "more\n", "go\n")
    assert answer == "go"
    assert "  HAVE IT OR CLASH: No." in shown and "src/big.py" in shown
    assert shown.count("Start this order?") == 2


async def test_what_was_typed_before_the_question_is_no_answer(terminal: int) -> None:
    os.write(terminal, b"go\n")
    assert (await _type(terminal, "no\n"))[0] == "no"


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGHUP])
async def test_ctrl_c_and_a_hang_up_are_no_answer(terminal: int, number: int) -> None:
    before = signal.getsignal(number)
    out = io.StringIO()
    task = asyncio.create_task(OrderQuestion(Console(file=out))(_advice()))
    await _asked(out, 1)
    os.kill(os.getpid(), number)
    assert await asyncio.wait_for(task, 5) is None
    assert signal.getsignal(number) == before


async def test_a_closed_terminal_is_no_answer(terminal: int) -> None:
    out = io.StringIO()
    task = asyncio.create_task(OrderQuestion(Console(file=out))(_advice()))
    await _asked(out, 1)
    os.close(terminal)
    assert await asyncio.wait_for(task, 5) is None
