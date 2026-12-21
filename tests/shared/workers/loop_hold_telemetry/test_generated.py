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


from shared.workers.loop_hold_telemetry import make_sample_queue


# ID: d08870f0-1e64-40b5-a6af-8704e13108fe
def test_make_sample_queue():
    async def _run() -> None:
        queue = make_sample_queue()
        assert isinstance(queue, asyncio.Queue)
        assert queue.maxsize == 1024
        assert queue.empty()

        sample = {"event": "loop_hold", "duration_ms": 42}
        queue.put_nowait(sample)
        assert not queue.empty()
        assert queue.qsize() == 1
        assert queue.get_nowait() == sample

    asyncio.run(_run())


import logging

from shared.workers.loop_hold_telemetry import SlowCallbackBlackboardHandler


# ID: 7dcd174b-2735-4966-9e03-5d75364db506
def test_SlowCallbackBlackboardHandler_emit():
    queue: asyncio.Queue[dict[str, object]] = asyncio.Queue()
    handler = SlowCallbackBlackboardHandler(queue)

    handle = MagicMock()
    handle.__str__.return_value = "<Task name='foo_worker'>"
    record = logging.LogRecord(
        name="asyncio",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Executing %s took %.3f seconds",
        args=(handle, 1.5),
        exc_info=None,
    )

    SlowCallbackBlackboardHandler.emit(handler, record)

    assert not queue.empty()
    sample = queue.get_nowait()
    assert sample["stem"] == "foo"
    assert sample["duration_sec"] == 1.5





# ID: c08abcaa-5949-48bf-931b-630321c911ce
def test_SlowCallbackBlackboardHandler():
    sample_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=10)
    handler = SlowCallbackBlackboardHandler(sample_queue)

    handle_repr = "<Task pending name='my_worker' coro=<...>>"
    record = logging.LogRecord(
        name="asyncio",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="Executing %s took %.3f seconds",
        args=(handle_repr, 0.25),
        exc_info=None,
    )

    handler.emit(record)

    sample = sample_queue.get_nowait()
    assert sample["stem"] == "my"
    assert sample["duration_sec"] == 0.25
    assert sample["handle_repr"] == handle_repr
    assert isinstance(sample["ts"], str)
