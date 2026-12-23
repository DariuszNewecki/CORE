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


# ID: b52a49ef-b60b-4482-a70e-f46d1565e75b
async def test_QdrantService_upsert_points():
    mock_client = MagicMock()
    mock_client.upsert = AsyncMock(return_value=None)

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=384,
        client=mock_client,
    )

    points = [{"id": 1, "vector": [0.1, 0.2, 0.3], "payload": {"key": "value"}}]

    result = await service.upsert_points(
        collection_name="test_collection", points=points
    )

    assert result is None
    mock_client.upsert.assert_awaited_once_with(
        collection_name="test_collection", points=points, wait=True
    )


# ID: c2bac2f0-ccb6-4a80-9e91-85db3fce7439
async def test_QdrantService_scroll_all_points():
    mock_client = MagicMock()
    page = [MagicMock(name="point1"), MagicMock(name="point2")]
    mock_client.scroll = AsyncMock(side_effect=[(page, None)])

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=384,
        client=mock_client,
    )

    result = await service.scroll_all_points(
        with_payload=True, with_vectors=False, page_size=100
    )

    assert result == page
    mock_client.scroll.assert_awaited_once_with(
        collection_name="test_collection",
        limit=100,
        offset=None,
        with_payload=True,
        with_vectors=False,
    )


import pytest


@pytest.mark.asyncio
# ID: 4e2a176d-92f2-44d9-af8f-373c33b789f1
async def test_QdrantService_search():
    client = MagicMock()
    point = MagicMock()
    result = MagicMock()
    result.points = [point]
    client.query_points = AsyncMock(return_value=result)

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=4,
        client=client,
    )

    points = await service.search(
        collection_name="test_collection",
        query_vector=[0.1, 0.2, 0.3, 0.4],
        limit=3,
    )

    assert points == [point]
    client.query_points.assert_awaited_once_with(
        collection_name="test_collection",
        query=[0.1, 0.2, 0.3, 0.4],
        limit=3,
        query_filter=None,
        score_threshold=None,
    )


# ID: 9efbd382-2cfe-41e8-bd06-ed57efe795ac
async def test_QdrantService_upsert_symbol_vectors_bulk() -> None:
    mock_client = MagicMock()
    service = QdrantService(
        url="http://qdrant:6333",
        collection_name="symbols",
        vector_size=4,
        client=mock_client,
    )
    service.upsert_points = AsyncMock()

    items = [
        (
            "point-1",
            [0.1, 0.2, 0.3, 0.4],
            {
                "file_path": "a.py",
                "source_path": "src/a.py",
                "source_type": "python",
                "chunk_id": "chunk-1",
                "content_sha256": "a" * 64,
            },
        ),
        (
            "point-2",
            [0.5, 0.6, 0.7, 0.8],
            {
                "file_path": "b.py",
                "source_path": "src/b.py",
                "source_type": "python",
                "chunk_id": "chunk-2",
                "content_sha256": "b" * 64,
            },
        ),
    ]

    result = await service.upsert_symbol_vectors_bulk(
        items,
        model="test-model",
        model_rev="rev-1",
        wait=True,
    )

    assert result == ["point-1", "point-2"]
    service.upsert_points.assert_awaited_once()
    args, kwargs = service.upsert_points.call_args
    assert args[0] == "symbols"
    points = args[1]
    assert len(points) == 2
    assert kwargs == {"wait": True}


import pytest


@pytest.mark.asyncio
# ID: cc1e4801-2a0b-420e-8b6a-7bd0f8bc8480
async def test_QdrantService_get_vector_by_id():
    mock_client = MagicMock()
    record = MagicMock()
    record.vector = [0.1, 0.2, 0.3]
    mock_client.retrieve = AsyncMock(return_value=[record])

    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=3,
        client=mock_client,
    )

    result = await service.get_vector_by_id("point-123")

    assert result == [0.1, 0.2, 0.3]
    mock_client.retrieve.assert_awaited_once_with(
        collection_name="test_collection",
        ids=["point-123"],
        with_vectors=True,
        with_payload=False,
    )


# ID: 63d22c82-92a4-4cc1-bdcb-4616a63a3f60
async def test_QdrantService_search_similar():
    mock_client = MagicMock()
    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=4,
        client=mock_client,
    )

    hit_one = MagicMock()
    hit_one.score = 0.95
    hit_one.payload = {"text": "alpha"}
    hit_two = MagicMock()
    hit_two.score = 0.80
    hit_two.payload = {"text": "beta"}

    mock_search = AsyncMock(return_value=[hit_one, hit_two])
    service.search = mock_search

    results = await service.search_similar([1, 2, 3, 4], limit=2)

    mock_search.assert_awaited_once_with(
        collection_name="test_collection",
        query_vector=[1.0, 2.0, 3.0, 4.0],
        limit=2,
        query_filter=None,
    )
    assert results == [
        {"score": 0.95, "payload": {"text": "alpha"}},
        {"score": 0.80, "payload": {"text": "beta"}},
    ]





# ID: df5780b8-f9e5-4de3-b06b-14e3c8c804c2
async def test_QdrantService_get_stored_hashes():
    mock_client = MagicMock()
    service = QdrantService(
        url="http://localhost:6333",
        collection_name="test_collection",
        vector_size=4,
        client=mock_client,
    )

    point_one = MagicMock()
    point_one.id = "point-1"
    point_one.payload = {"content_sha256": "abc123"}

    point_two = MagicMock()
    point_two.id = "point-2"
    point_two.payload = {"content_sha256": "def456"}

    point_three = MagicMock()
    point_three.id = "point-3"
    point_three.payload = {"other_field": "ignored"}

    service.scroll_all_points = AsyncMock(
        return_value=[point_one, point_two, point_three]
    )

    result = await service.get_stored_hashes()

    service.scroll_all_points.assert_awaited_once_with(
        with_payload=True,
        with_vectors=False,
        collection_name="test_collection",
    )
    assert result == {"point-1": "abc123", "point-2": "def456"}
