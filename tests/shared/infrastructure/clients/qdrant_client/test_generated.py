from __future__ import annotations

from shared.infrastructure.clients.qdrant_client import VectorNotFoundError


# ID: 1a1bff7f-d595-42e9-b59c-4e79bb69e8ef
def test_VectorNotFoundError():
    error = VectorNotFoundError("vector 123 not found")
    assert isinstance(error, VectorNotFoundError)
    assert isinstance(error, RuntimeError)
    assert str(error) == "vector 123 not found"


import pytest

from shared.infrastructure.clients.qdrant_client import InvalidPayloadError


# ID: 3e52e9d8-cf71-4cbb-99fd-e4f8b80b108b
def test_InvalidPayloadError():
    exc = InvalidPayloadError("payload missing 'embedding' field")
    assert isinstance(exc, ValueError)
    assert str(exc) == "payload missing 'embedding' field"

    with pytest.raises(InvalidPayloadError):
        raise InvalidPayloadError("bad payload")


from unittest.mock import AsyncMock, MagicMock

from shared.infrastructure.clients.qdrant_client import QdrantService


# ID: 4a002b39-d904-4d38-8ca2-b2a495a8fb37
def test_QdrantService():
    """Happy path: service initializes with an injected mock client and exposes settings."""
    mock_client = MagicMock()
    mock_client.get_collections = AsyncMock()

    service = QdrantService(
        url="http://localhost:6333",
        api_key="test-key",
        collection_name="test_collection",
        vector_size=384,
        client=mock_client,
    )

    assert service.url == "http://localhost:6333"
    assert service.api_key == "test-key"
    assert service.collection_name == "test_collection"
    assert service.vector_size == 384
    assert service.client is mock_client


# ID: 286cddea-40fd-4928-9faa-d4ff362b312e
async def test_QdrantService_ensure_collection():
    from shared.infrastructure.clients.qdrant_client import QdrantService

    mock_client = AsyncMock()
    collection = MagicMock()
    collection.name = "test_collection"
    collections_response = MagicMock()
    collections_response.collections = [collection]
    mock_client.get_collections = AsyncMock(return_value=collections_response)

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=768,
        client=mock_client,
    )

    await service.ensure_collection()

    mock_client.get_collections.assert_awaited_once()
    mock_client.recreate_collection.assert_not_awaited()


@pytest.mark.asyncio
# ID: 836ff909-fec1-45fb-8ace-e2c5b0176975
async def test_QdrantService_drop_and_recreate_collection():
    mock_client = MagicMock()
    mock_client.recreate_collection = AsyncMock()

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=384,
        client=mock_client,
    )

    await service.drop_and_recreate_collection("my_collection", vector_size=768)

    mock_client.recreate_collection.assert_awaited_once()
    call_kwargs = mock_client.recreate_collection.await_args.kwargs
    assert call_kwargs["collection_name"] == "my_collection"
    assert call_kwargs["on_disk_payload"] is True
    assert call_kwargs["vectors_config"].size == 768



import pytest


@pytest.mark.asyncio
# ID: 42097670-0aea-4918-8b2d-823949adcea6
async def test_QdrantService_list_collections():
    mock_client = MagicMock()
    collection_a = MagicMock()
    collection_a.name = "alpha"
    collection_b = MagicMock()
    collection_b.name = "beta"
    mock_response = MagicMock()
    mock_response.collections = [collection_a, collection_b]
    mock_client.get_collections = AsyncMock(return_value=mock_response)

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=384,
        client=mock_client,
    )

    result = await service.list_collections()

    assert result == ["alpha", "beta"]
    mock_client.get_collections.assert_awaited_once_with()
