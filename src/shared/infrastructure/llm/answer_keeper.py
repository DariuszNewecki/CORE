# src/shared/infrastructure/llm/answer_keeper.py
"""The answers the AI gave during one piece of work, word for word (#1732).

``core.llm_exchange_log`` holds no text by design, and what the caller makes
of an answer (code, JSON) leaves the rest out. ``keep_answers`` hands every
answer given inside its block to the caller, those that were then rejected
included, with the reason the model stopped.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


_AT_LIMIT = frozenset({"length", "max_tokens"})


@dataclass(frozen=True)
# ID: d0fadfef-469c-4dc2-9d38-cc425dd38d8c
class KeptAnswer:
    """One answer. ``stop_reason`` is the provider's own word, if it gave one;
    ``model`` is the model that answered, which a fallback can change."""

    text: str
    stop_reason: str | None = None
    model: str | None = None

    # ID: e7ab8bab-6f2d-44b6-894f-8dddaeca5306
    def why_stopped(self) -> str:
        """For a person."""
        if self.stop_reason is None:
            return "not reported"
        if self.stop_reason in _AT_LIMIT:
            return f"cut off at the token limit ({self.stop_reason})"
        return self.stop_reason


_current: ContextVar[list[KeptAnswer] | None] = ContextVar("llm_answers", default=None)


@contextmanager
# ID: 6d134217-531b-41d6-bd64-11599f50aabd
def keep_answers() -> Iterator[list[KeptAnswer]]:
    """Collect every AI answer given inside the block."""
    answers: list[KeptAnswer] = []
    token = _current.set(answers)
    try:
        yield answers
    finally:
        _current.reset(token)


# ID: 8b4c9557-84a4-43d6-bfb0-072127ebabb1
def record_answer(text: str, stop_reason: str | None, model: str | None = None) -> None:
    """Add one answer to the current block, if there is one."""
    answers = _current.get()
    if answers is not None:
        answers.append(KeptAnswer(text, stop_reason, model))
