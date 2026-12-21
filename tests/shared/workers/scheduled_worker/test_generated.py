from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from shared.workers.scheduled_worker import ScheduledWorker


# ID: 72340ebb-6b6f-439c-b226-17d52209934d
def test_ScheduledWorker_run_loop():
    class _ConcreteScheduledWorker(ScheduledWorker):
        def __init__(self) -> None:
            pass

        # ID: 24539295-ac58-40ec-b931-4c969641b2df
        async def run(self) -> None:  # type: ignore[override]
            self._cycle_post_count = 1

    worker = _ConcreteScheduledWorker()
    worker._worker_name = "test_worker"
    worker.declaration_name = "test_worker"
    worker._max_interval = 60
    worker._glide_off = 10
    worker._cycle_post_count = 0
    worker._start_until_ready = AsyncMock()
    worker._suspended_for_stale_code = AsyncMock(return_value=False)
    worker._blackboard = MagicMock()
    worker._blackboard._post_entry = AsyncMock()

    seen_runs = 0
    original_run = worker.run

    # ID: ad6f810e-2926-4e12-9aaf-715d3bcbff72
    async def counting_run():
        nonlocal seen_runs
        seen_runs += 1
        await original_run()

    worker.run = AsyncMock(side_effect=counting_run)

    sleep_calls = []

    # ID: 5d65996c-7204-4736-9c15-d4ad70984846
    async def fake_sleep(delay):
        sleep_calls.append(delay)
        raise asyncio.CancelledError()

    with patch("shared.workers.scheduled_worker.asyncio.sleep", side_effect=fake_sleep):
        try:
            asyncio.run(worker.run_loop())
        except asyncio.CancelledError:
            pass

    worker._start_until_ready.assert_awaited_once()
    worker.run.assert_awaited()
    assert seen_runs == 1
    assert len(sleep_calls) == 1
    assert sleep_calls[0] >= 0
    worker._blackboard._post_entry.assert_not_awaited()



import pytest


# ID: afe262e3-f3f0-4e1d-99a8-029a2b015921
def test_ScheduledWorker():
    class _TestWorker(ScheduledWorker):
        declaration_name = "test_worker"

        def __init__(self):
            # Bypass base Worker init machinery; set only what run_loop needs.
            self.declaration_name = "test_worker"
            self._worker_name = "test_worker"
            self._declaration = {
                "mandate": {"schedule": {"max_interval": 60, "glide_off": 10}}
            }
            self._max_interval = 60
            self._glide_off = 10
            self._cycle_post_count = 0
            self._blackboard = MagicMock()
            self._register = AsyncMock()
            self._before_loop = AsyncMock()
            self._suspended_for_stale_code = AsyncMock(return_value=False)

        # ID: cb550a24-0414-407b-b5eb-38466f4968ea
        async def run(self):
            self._cycle_post_count += 1

    worker = _TestWorker()

    sleep_calls = {"n": 0}

    # ID: a1473e16-cc57-464e-a786-48c597c6f4de
    async def fake_sleep(_delay):
        sleep_calls["n"] += 1
        if sleep_calls["n"] >= 2:
            raise asyncio.CancelledError()

    with patch("shared.workers.scheduled_worker.asyncio.sleep", side_effect=fake_sleep):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(worker.run_loop())

    worker._register.assert_awaited()
    worker._before_loop.assert_awaited()
    assert worker._cycle_post_count == 1
