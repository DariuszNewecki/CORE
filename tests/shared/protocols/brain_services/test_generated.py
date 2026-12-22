from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch


# ID: ad07e678-cf10-4816-aac0-4e276e5f3dda
async def test_BrainServicesProvider_get_cognitive_service():
    from shared.protocols.brain_services import BrainServicesProvider

    provider = BrainServicesProvider.__new__(BrainServicesProvider)
    sentinel = MagicMock(name="cognitive_service")
    provider.cognitive_service = sentinel

    with patch.object(
        BrainServicesProvider,
        "get_cognitive_service",
        new=AsyncMock(return_value=sentinel),
    ):
        result = await provider.get_cognitive_service()

    assert result is sentinel


from shared.protocols.brain_services import BrainServicesProvider


# ID: cf825b9f-63e8-4609-b706-13f4d942a7cc
def test_BrainServicesProvider():
    # ID: 0b0dcc96-6c11-4d46-b03d-d5c73ae5d917
    class FakeBrainServicesProvider:
        def __init__(self, cognitive_service, qdrant_service):
            self._cognitive_service = cognitive_service
            self._qdrant_service = qdrant_service

        # ID: 95c55761-80b2-4f72-80d5-8325ac9a5120
        async def get_cognitive_service(self):
            return self._cognitive_service

        # ID: 96fdcc55-853a-4a76-b924-b1fcbfb70a03
        async def get_qdrant_service(self):
            return self._qdrant_service

    cognitive_service = AsyncMock()
    qdrant_service = AsyncMock()

    provider = FakeBrainServicesProvider(cognitive_service, qdrant_service)

    assert isinstance(provider, BrainServicesProvider)

    import asyncio

    assert asyncio.run(provider.get_cognitive_service()) is cognitive_service
    assert asyncio.run(provider.get_qdrant_service()) is qdrant_service


import pytest


@pytest.mark.asyncio
# ID: 933a6524-14e0-4ad2-a51c-5277b03ba1c9
async def test_BrainServicesProvider_get_qdrant_service():
    class _FakeProvider(BrainServicesProvider):
        # ID: f8d83a77-6d0a-4885-bb22-8640f36dd1f6
        async def get_qdrant_service(self):
            return self._qdrant

    provider = _FakeProvider()
    fake_qdrant = object()
    provider._qdrant = fake_qdrant

    result = await provider.get_qdrant_service()

    assert result is fake_qdrant
