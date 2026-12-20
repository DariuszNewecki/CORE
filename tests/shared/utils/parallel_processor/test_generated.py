from __future__ import annotations

from unittest.mock import AsyncMock, patch


# ID: 13ab9d8f-b4b9-4568-aab3-d1779c7f85e1
async def test_ThrottledParallelProcessor_run_async():
    from shared.utils.parallel_processor import ThrottledParallelProcessor

    items = ["a", "b", "c"]

    # ID: 428f09ec-58b6-4948-8431-65d23e740d3f
    async def worker_fn(item):
        return item.upper()

    with patch("shared.utils.parallel_processor.settings") as mock_settings:
        mock_settings.CORE_MAX_CONCURRENT_REQUESTS = 4
        processor = ThrottledParallelProcessor(description="Test")

        processor._process_items_async = AsyncMock(return_value=["A", "B", "C"])

        result = await processor.run_async(items, worker_fn)

        assert result == ["A", "B", "C"]
        processor._process_items_async.assert_awaited_once_with(items, worker_fn)


import asyncio

import pytest

from shared.utils.parallel_processor import ThrottledParallelProcessor


@pytest.mark.asyncio
# ID: 7220272e-4a05-46b7-9c87-593dd3f0a130
async def test_ThrottledParallelProcessor():
    processor = ThrottledParallelProcessor(description="test run")

    items = [1, 2, 3]
    calls: list[int] = []

    # ID: 46d0acc2-fc6a-4de4-bcd6-95dfe8d397af
    async def worker_fn(x: int) -> int:
        calls.append(x)
        await asyncio.sleep(0)
        return x * 2

    results = await processor.run_async(items, worker_fn)

    assert sorted(results) == [2, 4, 6]
    assert sorted(calls) == [1, 2, 3]
