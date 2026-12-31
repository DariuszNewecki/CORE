# tests/shared/infrastructure/llm/test_spend_meter.py
"""What one piece of work cost (#1728)."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from shared.infrastructure.llm.spend_meter import measure_spend, record_call


async def test_counts_the_calls_of_the_block_and_its_tasks_only() -> None:
    async def call(cost: Decimal | None) -> None:
        record_call(cost)

    record_call(Decimal("9"))
    with measure_spend() as spend:
        await call(Decimal("0.01"))
        await asyncio.gather(call(Decimal("0.02")), call(None))
    record_call(Decimal("9"))

    assert spend.as_payload() == {"usd": 0.03, "calls": 3, "unpriced": 1}
    assert spend.as_text() == (
        "AI cost USD 0.0300 in 3 call(s), 1 of them without a known price"
    )
