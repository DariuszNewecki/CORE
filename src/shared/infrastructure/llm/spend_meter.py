# src/shared/infrastructure/llm/spend_meter.py
"""What the AI calls of one piece of work cost (#1728).

``core.llm_exchange_log`` says what a role cost, not which work a call was
for. ``measure_spend`` counts the calls made inside its block, those of tasks
started there included.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal


@dataclass
# ID: f439e72f-16ef-4290-a291-8b7e579251be
class Spend:
    """The calls counted so far."""

    usd: Decimal = Decimal(0)
    calls: int = 0
    unpriced: int = 0

    # ID: 1af57870-6438-4b22-b5cc-d9c1a0e1b55e
    def as_text(self) -> str:
        """For a person: the cost, and whether it is complete."""
        text = f"AI cost USD {self.usd:.4f} in {self.calls} call(s)"
        if self.unpriced:
            text += f", {self.unpriced} of them without a known price"
        return text

    # ID: 2334474e-e3f8-44ef-91ad-d960db4b0110
    def as_payload(self) -> dict[str, float | int]:
        """For a record."""
        return {
            "usd": float(self.usd),
            "calls": self.calls,
            "unpriced": self.unpriced,
        }


_current: ContextVar[Spend | None] = ContextVar("llm_spend", default=None)


@contextmanager
# ID: 1465389e-2063-4144-bbba-e2fa3f99765e
def measure_spend() -> Iterator[Spend]:
    """Count the cost of every AI call made inside the block."""
    spend = Spend()
    token = _current.set(spend)
    try:
        yield spend
    finally:
        _current.reset(token)


# ID: 8b85f209-7b79-4bc9-a395-f9ee851c0576
def record_call(cost: Decimal | None) -> None:
    """Add one call to the current measurement; ``None`` is an unknown price."""
    spend = _current.get()
    if spend is None:
        return
    spend.calls += 1
    if cost is None:
        spend.unpriced += 1
    else:
        spend.usd += cost
