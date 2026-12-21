from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.workers.loop_hold_telemetry import drain_loop_hold_samples


@pytest.mark.asyncio
# ID: cb65e669-0a90-4ef8-8fe8-c796abf112ac
async def test_drain_loop_hold_samples():
    sample_queue: asyncio.Queue[dict] = asyncio.Queue()
    await sample_queue.put(
        {
            "stem": "worker_a",
            "duration_sec": 0.42,
            "handle_repr": "<Handle>",
            "ts": 1234.5,
        }
    )

    worker = MagicMock()
    worker.post_observation = AsyncMock()

    workers_by_stem = {"worker_a": worker}

    task = asyncio.create_task(drain_loop_hold_samples(sample_queue, workers_by_stem))

    # Wait until the sample has been processed
    for _ in range(100):
        if worker.post_observation.await_count:
            break
        await asyncio.sleep(0.01)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    worker.post_observation.assert_awaited_once_with(
        subject="loop_hold.sample::worker_a",
        payload={
            "duration_sec": 0.42,
            "handle_repr": "<Handle>",
            "ts": 1234.5,
        },
        status="abandoned",
    )
