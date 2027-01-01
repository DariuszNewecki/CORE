# tests/will/autonomy/test_order_fit.py
"""Whether an order's prompts fit the models, before anything is paid (#1762)."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from will.autonomy.order_fit import OrderFit, order_fit


_REPO = Path(__file__).resolve().parents[3]


async def _fit(goal: str = "", **windows: int | None) -> OrderFit:
    """Planner and RemoteCoder with the given windows; ``Tester`` is the
    strongest planner, when it is another model."""

    async def client(role: str, high_reasoning: bool = False) -> MagicMock:
        if high_reasoning and "Tester" in windows:
            role = "Tester"
        return MagicMock(model_window=AsyncMock(return_value=(role, windows[role])))

    return await order_fit(MagicMock(aget_client_for_role=client), _REPO, goal)


@pytest.mark.parametrize(
    ("planner", "author", "fits", "said"),
    [
        (4096, 32768, False, "planning needs at least about"),
        (32768, 4096, False, "writing the code needs at least about"),
        (32768, 32768, True, "RemoteCoder has 32768"),
        (32768, None, None, "the window of RemoteCoder is unknown"),
        (4096, None, False, "Planner has 4096"),
    ],
)
async def test_an_order_is_compared_with_the_windows(
    planner: int | None, author: int | None, fits: bool | None, said: str
) -> None:
    fit = await _fit(Planner=planner, RemoteCoder=author)
    assert fit.fits is fits
    assert said in fit.detail
    assert ("--chat-model" in fit.detail) is (fits is False)


async def test_the_author_of_the_test_is_counted_with_its_own_model() -> None:
    fit = await _fit(Planner=10**6, RemoteCoder=10**6, Tester=16000)
    assert fit.fits is False
    assert "writing the test needs at least about" in fit.detail
    assert "Tester has 16000" in fit.detail


async def test_the_author_needs_room_for_the_file_the_order_names() -> None:
    def writing(fit: OrderFit) -> int:
        found = re.search(r"writing the code needs at least about (\d+)", fit.detail)
        assert found
        return int(found[1])

    big = "src/body/atomic/assisted_actions.py"
    roomy = {"Planner": 10**6, "RemoteCoder": 10**6}
    more = writing(await _fit(f"Change {big}.", **roomy)) - writing(await _fit(**roomy))
    assert more >= len((_REPO / big).read_text()) // 3


async def test_what_cannot_be_checked_is_unknown() -> None:
    service = MagicMock(aget_client_for_role=AsyncMock(side_effect=ValueError("none")))
    fit = await order_fit(service, _REPO)
    assert fit.fits is None
    assert "ValueError: none" in fit.detail
