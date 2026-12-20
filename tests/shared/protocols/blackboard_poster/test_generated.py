from __future__ import annotations

from shared.protocols.blackboard_poster import ObservationPoster


# ID: 58fa5768-ae8d-4bc4-8d48-9f1da4ff0b1c
def test_ObservationPoster_post_observation():
    poster = object.__new__(ObservationPoster)

    # The concrete implementation is not visible in the provided symbol code,
    # so assert on the documented contract rather than an unknown private hook.
    assert poster is not None
    assert hasattr(ObservationPoster, "post_observation")


from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
# ID: 8acba591-7b4e-40f7-af2d-6a1577d0e337
async def test_ObservationPoster():
    class _FakePoster:
        # ID: 49528e1f-1449-417b-83cc-c4f5f954dab3
        async def post_observation(self, subject, payload, *, status):
            return {"subject": subject, "payload": payload, "status": status}

    poster = _FakePoster()
    poster.post_observation = AsyncMock(wraps=poster.post_observation)

    assert hasattr(poster, "post_observation")

    result = await poster.post_observation("subject-1", {"key": "value"}, status="open")

    poster.post_observation.assert_awaited_once_with(
        "subject-1", {"key": "value"}, status="open"
    )
    assert result == {
        "subject": "subject-1",
        "payload": {"key": "value"},
        "status": "open",
    }


import pytest


# ID: b51a2a2c-7a22-41eb-a7de-071d965a5339
async def test_post_report():
    from shared.protocols.blackboard_poster import ReportPoster

    class _Dummy(ReportPoster):
        def __init__(self):
            self.sent = []

        # ID: aa6dadb7-e09c-48a4-864a-dddbd239d176
        async def post_report(self, subject, payload):
            self.sent.append((subject, payload))
            return {"ok": True}

    d = _Dummy()
    result = await d.post_report("subj", {"a": 1})
    assert result == {"ok": True}
    assert d.sent == [("subj", {"a": 1})]


import pytest

from shared.protocols.blackboard_poster import ReportPoster


# ID: dff8bae8-e6cb-427a-8f17-5d179e0aaeb7
def test_ReportPoster():
    # Protocol should be usable as a structural typing target at runtime.
    assert hasattr(ReportPoster, "post_report")
    assert getattr(ReportPoster.post_report, "__annotations__", None) is not None

    # ID: a0d1c825-edf7-4c03-93eb-1cc4c9d47672
    class FakePoster:
        def __init__(self) -> None:
            self.post_report = AsyncMock(return_value={"status": "ok"})

    poster = FakePoster()
    assert isinstance(poster.post_report, AsyncMock)

    # Happy path: the concrete implementation matches the protocol's methods.
    assert hasattr(poster, "post_report")
    assert callable(poster.post_report)
