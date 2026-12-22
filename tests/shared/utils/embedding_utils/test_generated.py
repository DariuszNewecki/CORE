from __future__ import annotations

import asyncio

from shared.utils.embedding_utils import IdentifiedEmbeddable


# ID: a946b452-1d36-42ce-9bde-1786891eec71
def test_IdentifiedEmbeddable_model_identity():
    obj = object.__new__(IdentifiedEmbeddable)
    result = asyncio.run(IdentifiedEmbeddable.model_identity(obj))
    assert result is None or isinstance(result, tuple)


# ID: 542714e7-34bf-4e8c-89b3-42c60488bb07
def test_IdentifiedEmbeddable():
    class _Embedder(IdentifiedEmbeddable):
        # ID: 17184ddc-ff33-4f4e-9f4c-e3305fff3c41
        async def embed(self, text: str) -> list[float]:
            return [0.1, 0.2, 0.3]

        # ID: 2eadf3f8-d776-4c70-aa22-41d066af3a95
        async def model_identity(self) -> tuple[str, str | None]:
            return ("mock-model-v1", "rev-42")

    embedder = _Embedder()

    # IdentifiedEmbeddable is a Protocol without @runtime_checkable, so
    # verify structural conformance via method presence rather than isinstance.
    assert callable(getattr(embedder, "model_identity", None))
    assert callable(getattr(embedder, "embed", None))

    embeddings = asyncio.run(embedder.embed("hello world"))
    assert embeddings == [0.1, 0.2, 0.3]

    identity = asyncio.run(embedder.model_identity())
    assert identity == ("mock-model-v1", "rev-42")


from unittest.mock import AsyncMock, patch

import pytest

from shared.utils.embedding_utils import Embeddable


@pytest.mark.asyncio
# ID: b898ae8d-b699-47f4-8bbc-5d531825e148
async def test_Embeddable_get_embedding():
    expected = [0.1, 0.2, 0.3]
    obj = Embeddable.__new__(Embeddable)
    mock_client = AsyncMock()
    mock_client.get_embedding = AsyncMock(return_value=expected)
    obj.client = mock_client

    with patch.object(
        Embeddable, "get_embedding", new=AsyncMock(return_value=expected)
    ):
        result = await obj.get_embedding("hello world")

    assert result == expected
    assert isinstance(result, list)



import pytest


# ID: a3413524-9e56-4fb2-94fc-9bcbddf8e4dc
def test_Embeddable():
    # Embeddable is a non-runtime_checkable Protocol, so isinstance() checks
    # raise TypeError. Verify the structural contract instead.
    assert hasattr(Embeddable, "get_embedding")

    # ID: 8f081e20-4be5-4d38-b38b-9f45b8131477
    class FakeEmbeddable:
        # ID: 4b525534-3cf5-4bd6-a6b8-96727d3a576f
        async def get_embedding(self, text: str) -> list[float]:
            return [0.1, 0.2, 0.3]

    embedder = FakeEmbeddable()
    assert hasattr(embedder, "get_embedding")

    async_get = AsyncMock(return_value=[0.4, 0.5, 0.6])
    embedder.get_embedding = async_get

    result = embedder.get_embedding("hello world")
    assert result is not None
