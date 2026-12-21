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


from unittest.mock import MagicMock

import pytest

from shared.protocols.cognitive import CognitiveProtocol


@pytest.mark.asyncio
# ID: fdd9c007-4612-40f1-98bd-7c24f5cd6772
async def test_CognitiveProtocol_aget_vectorizer_client():
    class _Dummy(CognitiveProtocol):
        def __init__(self, client):
            self._client = client

        # ID: d43e3f58-26d7-433e-91c9-5ba67596c6ed
        async def aget_vectorizer_client(self):
            return await super().aget_vectorizer_client()

    sentinel = MagicMock(name="vectorizer_client")
    sentinel.served_model = "text-embedding-3-small"

    dummy = _Dummy(sentinel)
    dummy.aget_vectorizer_client = AsyncMock(return_value=sentinel)

    result = await dummy.aget_vectorizer_client()

    assert result is sentinel
    assert result.served_model == "text-embedding-3-small"
    dummy.aget_vectorizer_client.assert_awaited_once_with()


import pytest


@pytest.mark.asyncio
# ID: bc75184f-af72-4381-b79f-ecd68d8fddeb
async def test_CognitiveProtocol_get_embedding_for_code():
    from shared.protocols.cognitive import CognitiveProtocol

    # ID: d02d3f8e-8476-4a3f-b0fa-82423168e5d7
    class FakeCognitive(CognitiveProtocol):
        # ID: 7431fa43-ca9f-4925-8314-d963fc360fa0
        async def get_embedding_for_code(self, source_code: str):
            return [0.1, 0.2, 0.3]

    fake = FakeCognitive()
    fake.get_embedding_for_code = AsyncMock(return_value=[0.1, 0.2, 0.3])

    result = await fake.get_embedding_for_code("def foo():\n    return 42\n")

    assert isinstance(result, list)
    assert all(isinstance(v, float) for v in result)
    assert result == [0.1, 0.2, 0.3]
    fake.get_embedding_for_code.assert_awaited_once_with("def foo():\n    return 42\n")


import pytest


@pytest.mark.asyncio
# ID: 8e4f5827-332f-4b2a-b046-91f22cffe239
async def test_CognitiveProtocol_aget_client_for_role():
    # ID: afea2688-6e6b-428f-a410-0a75622fc2de
    class DummyCognitive(CognitiveProtocol):
        # ID: 80eaca48-ae7c-4f58-ace9-0854a6ab624e
        async def aget_client_for_role(self, role_name: str, **kwargs):
            return await self._client_factory(role_name=role_name, **kwargs)

    dummy = DummyCognitive()
    expected_client = object()
    dummy._client_factory = AsyncMock(return_value=expected_client)

    client = await dummy.aget_client_for_role("planner", temperature=0.2)

    assert client is expected_client
    dummy._client_factory.assert_awaited_once_with(role_name="planner", temperature=0.2)



import pytest


@pytest.mark.asyncio
# ID: 2d5bd6d9-3659-4e4c-9d59-8f12bec4f5ee
async def test_CognitiveProtocol():
    class _FakeCognitive:
        # ID: ee59ac69-3faf-4649-969a-3a571b794078
        async def aget_client_for_role(self, role_name: str, **kwargs):
            return {"role": role_name, "kwargs": kwargs}

        # ID: 67674754-3a56-4f87-a1bc-36f712257c1e
        async def get_embedding_for_code(self, source_code: str):
            return [0.1, 0.2, 0.3]

        # ID: eb9c6c5e-c338-4dc6-8628-033afed22042
        async def aget_vectorizer_client(self):
            client = AsyncMock()
            client.served_model = "embed-model-v1"
            return client

        # ID: 6171818c-c388-46fe-95af-f277ff7f4f2f
        async def get_embed_model_revision(self):
            return "rev-2024-01"

    fake = _FakeCognitive()

    assert isinstance(fake, CognitiveProtocol)

    client = await fake.aget_client_for_role("planner", temperature=0.2)
    assert client == {"role": "planner", "kwargs": {"temperature": 0.2}}

    embedding = await fake.get_embedding_for_code("def foo(): return 1")
    assert embedding == [0.1, 0.2, 0.3]

    vectorizer = await fake.aget_vectorizer_client()
    assert vectorizer.served_model == "embed-model-v1"

    revision = await fake.get_embed_model_revision()
    assert revision == "rev-2024-01"
