# src/cli/logic/order_question.py
"""Shows the advice on an order in the terminal and asks: go or no?

Facts (looked up by CORE) and advice (an AI's opinion) are separate blocks.
Every line of the AI's text is indented and stripped of control characters, so
that it can't pass for anything else on the screen.
"""

from __future__ import annotations

import asyncio
import os
import re
import signal
import sys
import termios
from typing import Any

from rich.console import Console

from will.autonomy.order_advice import GO, NO, OrderAdvice


_CONTROL = re.compile(
    r"[^\S\n ]|[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]"
)
_QUESTION = "Start this order? Type go, no, or more for the full answer:"
_LINE = 200  # characters of an answer's part on the first screen
_LONG = 600  # a question must stay complete enough to answer


# ID: 85360a35-35b3-4cfc-bdfd-576b8b221d50
def has_terminal() -> bool:
    """True when a person can type an answer."""
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):  # no stdin, or a closed one
        return False


# ID: 8cfa01dc-a53f-4312-8ec0-e0004dd316c4
class OrderQuestion:
    """Asks the governor about one order and keeps the answer."""

    def __init__(self, console: Console) -> None:
        self._console = console
        self.answer: str | None = None

    async def __call__(self, advice: OrderAdvice) -> str | None:
        """``go``, ``no``, or None after Ctrl-C or a closed input."""
        self._print("\n".join(screen(advice)))
        while True:
            self._print(f"\n{_QUESTION}")
            typed = await _typed_line()
            if typed is None:
                return None
            typed = typed.strip()
            if typed in (GO, NO):
                self.answer = typed
                return typed
            if typed == "more":
                self._print("\n".join(full_answer(advice)))

    def _print(self, text: str) -> None:
        # The text is not ours: no markup, no colours read into it.
        self._console.print(text, markup=False, highlight=False, soft_wrap=True)


# ID: fc374c34-8af6-4f72-92db-8ac92d108b8f
def screen(advice: OrderAdvice) -> list[str]:
    """The first screen, line by line."""
    lines = [f"Order: {_cut(advice.order, _LINE)}", "", "FACTS (looked up by CORE)"]
    lines += [f"  {_clean(fact)}" for fact in advice.facts]
    lines.append("")
    if advice.answer is None:
        return [*lines, f"No advice: {_cut(advice.failure, _LONG)}"]
    lines.append(_advice_title(advice))
    summary = advice.summary()
    if summary is None:
        return [*lines, "  outcome not readable; the whole answer:", *_whole(advice)]
    return [
        *lines,
        f"  Outcome: {summary.outcome}",
        f"  Problem: {_cut(summary.problem, _LINE)}",
        f"  Why:     {_cut(summary.why, _LINE)}",
        f"  Question for you: {_cut(summary.question, _LONG)}",
    ]


# ID: df23d2ce-8ef5-40e9-8e4b-9649c1e1c24b
def full_answer(advice: OrderAdvice) -> list[str]:
    """What ``more`` shows."""
    if advice.answer is None:
        return ["", f"There is no answer to show: {_cut(advice.failure, _LONG)}"]
    lines = ["", _advice_title(advice), *_whole(advice)]
    if advice.left_out:
        lines += ["", "Not shown to the AI, or cut, because of the length:"]
        lines += [f"  {_clean(title)}" for title in advice.left_out]
    return lines


def _advice_title(advice: OrderAdvice) -> str:
    return (
        "ADVICE (an AI's opinion, not checked; "
        f"{_clean(advice.model)}, ${advice.usd:.2f})"
    )


def _whole(advice: OrderAdvice) -> list[str]:
    text = _CONTROL.sub(" ", advice.answer or "")
    return [f"  {line}".rstrip() for line in text.split("\n")]


def _clean(text: str) -> str:
    return " ".join(_CONTROL.sub(" ", text).split())


def _cut(text: str, most: int) -> str:
    text = _clean(text)
    if len(text) <= most:
        return text
    return text[: most - 4].rsplit(" ", 1)[0] + " ..."


async def _typed_line() -> str | None:
    """The next typed line; None on Ctrl-C, a hang-up or a closed input.

    Waits in the event loop, not in ``input()``: the worker renews its lease
    meanwhile, and Ctrl-C has no blocked thread to wait for.
    """
    descriptor = sys.stdin.fileno()
    # What was typed before the question was on the screen is no answer to it.
    termios.tcflush(descriptor, termios.TCIFLUSH)
    loop = asyncio.get_running_loop()
    line: asyncio.Future[str | None] = loop.create_future()

    def _finish(value: str | None) -> None:
        if not line.done():
            line.set_result(value)

    def _read() -> None:
        try:
            data = os.read(descriptor, 4096)
        except OSError:  # the terminal is gone
            data = b""
        _finish(data.decode(errors="replace") if data else None)

    def _stop(*_: Any) -> None:
        loop.call_soon_threadsafe(_finish, None)

    before = {s: signal.signal(s, _stop) for s in (signal.SIGINT, signal.SIGHUP)}
    loop.add_reader(descriptor, _read)
    try:
        return await line
    finally:
        loop.remove_reader(descriptor)
        for number, handler in before.items():
            signal.signal(number, signal.SIG_DFL if handler is None else handler)
