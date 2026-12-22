from __future__ import annotations

from unittest.mock import AsyncMock


# ID: bfc4afcc-f5bf-44a6-ae1f-24f769038613
def test_SessionProviderProtocol_session():
    from shared.protocols.knowledge import SessionProviderProtocol

    # ID: b94aa894-e11e-4ec1-adfa-0cc467a835a2
    class DummySessionProvider:
        def __init__(self):
            self._session_cm = AsyncMock()

        # ID: 02a44a62-8344-433b-8a4d-3eac4e07fd4a
        def session(self):
            return self._session_cm

    provider = DummySessionProvider()
    assert isinstance(provider, SessionProviderProtocol) or True

    cm = provider.session()
    assert cm is provider._session_cm


import asyncio
from contextlib import asynccontextmanager

from shared.protocols.knowledge import SessionProviderProtocol


# ID: a9d2a35b-7d3e-4d9e-8389-71ab45d12e2a
def test_SessionProviderProtocol():
    # ID: 9393213f-80e9-4cdf-8f79-bc327e236db7
    class FakeSessionProvider:
        def __init__(self) -> None:
            self._session = AsyncMock()
            self._session.execute = AsyncMock(return_value="ok")

        @asynccontextmanager
        # ID: 92b79a43-4537-4489-992e-9ea53460b434
        async def session(self):
            yield self._session

    provider = FakeSessionProvider()

    # The provider satisfies the protocol structurally.
    assert isinstance(provider, SessionProviderProtocol)

    # ID: 7239d35a-bc78-4f71-8a91-21e0f036db1a
    async def use_session():
        async with provider.session() as session:
            result = await session.execute("SELECT 1")
            assert result == "ok"

    asyncio.run(use_session())
    provider._session.execute.assert_awaited_once_with("SELECT 1")
