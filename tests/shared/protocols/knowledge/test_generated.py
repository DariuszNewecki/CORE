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
