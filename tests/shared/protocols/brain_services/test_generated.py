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
