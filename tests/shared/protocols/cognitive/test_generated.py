from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
# ID: 2a88e201-b835-4907-89af-21bc81e3086f
async def test_get_embed_model_revision():
    from shared.protocols.cognitive import CognitiveProtocol

    # The symbol is an async protocol method; instantiate a concrete stub that
    # implements the happy path and verify the awaitable contract.
    class _Stub(CognitiveProtocol):
        # ID: 1e6f28f6-b0ae-4216-a8d0-5fbd17d3f2b9
        async def get_embed_model_revision(self) -> str | None:
            return "2024-01-15"

    stub = _Stub()
    result = await stub.get_embed_model_revision()
    assert result == "2024-01-15"

    # None is also a valid happy-path return when the revision is unset.
    stub.get_embed_model_revision = AsyncMock(return_value=None)  # type: ignore[assignment]
    assert await stub.get_embed_model_revision() is None
    stub.get_embed_model_revision.assert_awaited_once()
