from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from shared.infrastructure.vector.vector_index_service import VectorIndexService


# ID: 7909058b-77f7-4bb6-870f-b00d8a953c99
def test_VectorIndexService():
    qdrant = MagicMock()
    qdrant.ensure_collection = AsyncMock()
    qdrant.get_stored_hashes = AsyncMock(return_value={})
    qdrant.upsert_symbol_vectors_bulk = AsyncMock()

    hit = SimpleNamespace(
        score=0.9, payload={"item_id": "intent:one", "source_path": "a.json"}
    )
    qdrant.search = AsyncMock(return_value=[hit])

    embedder = MagicMock()
    embedder.get_embedding = AsyncMock(return_value=[0.1, 0.2, 0.3])
    embedder.model_identity = AsyncMock(return_value=("test-model", "rev-1"))

    service = VectorIndexService(
        qdrant, "test_collection", embedder=embedder, vector_dim=3
    )

    asyncio.run(service.ensure_collection())
    qdrant.ensure_collection.assert_awaited_once_with(
        collection_name="test_collection", vector_size=3
    )

    item = SimpleNamespace(
        item_id="intent:one",
        text="hello world",
        payload={"content_sha256": "abc123", "file_path": "a.json"},
    )

    results = asyncio.run(service.index_items([item]))
    assert len(results) == 1
    qdrant.upsert_symbol_vectors_bulk.assert_awaited_once()

    query_results = asyncio.run(service.query("hello", limit=1))
    assert query_results == [
        {"score": 0.9, "payload": {"item_id": "intent:one", "source_path": "a.json"}}
    ]
    qdrant.search.assert_awaited_once_with(
        collection_name="test_collection",
        query_vector=[0.1, 0.2, 0.3],
        limit=1,
        score_threshold=None,
    )


import pytest


@pytest.mark.asyncio
# ID: 48923bdf-5d37-4fad-a860-12c998a871d0
async def test_VectorIndexService_ensure_collection():
    qdrant_service = MagicMock()
    qdrant_service.ensure_collection = AsyncMock(return_value=None)

    embedder = MagicMock()

    service = VectorIndexService(
        qdrant_service=qdrant_service,
        collection_name="test_collection",
        embedder=embedder,
        vector_dim=768,
    )

    await service.ensure_collection()

    qdrant_service.ensure_collection.assert_awaited_once_with(
        collection_name="test_collection",
        vector_size=768,
    )


import pytest


@pytest.mark.asyncio
# ID: b526fff9-f07c-47cf-b20d-56188d918b3b
async def test_VectorIndexService_index_items():
    qdrant_service = MagicMock()
    qdrant_service.get_stored_hashes = AsyncMock(return_value={})

    embedder = MagicMock()
    embedder.embed = AsyncMock(return_value=[0.1, 0.2, 0.3])

    service = VectorIndexService(
        qdrant_service=qdrant_service,
        collection_name="test_collection",
        embedder=embedder,
        vector_dim=3,
    )

    item = MagicMock()
    item.item_id = "item-1"
    item.payload = {"content_sha256": "abc123"}

    expected_result = MagicMock()
    service._process_batch = AsyncMock(return_value=[expected_result])

    results = await service.index_items([item], batch_size=10)

    qdrant_service.get_stored_hashes.assert_awaited_once_with("test_collection")
    service._process_batch.assert_awaited_once()
    assert results == [expected_result]


# ID: 6cfb7bd4-d451-44de-acd2-a55768da2437
async def test_VectorIndexService_query():
    embedder = MagicMock()
    embedder.get_embedding = AsyncMock(return_value=[0.1, 0.2, 0.3])

    hit = MagicMock()
    hit.score = 0.95
    hit.payload = {"id": "doc-1", "text": "hello"}

    qdrant = MagicMock()
    qdrant.search = AsyncMock(return_value=[hit])

    service = VectorIndexService(
        qdrant_service=qdrant,
        collection_name="test_collection",
        embedder=embedder,
        vector_dim=3,
    )

    results = await service.query("hello world", limit=5, score_threshold=0.5)

    embedder.get_embedding.assert_awaited_once_with("hello world")
    qdrant.search.assert_awaited_once_with(
        collection_name="test_collection",
        query_vector=[0.1, 0.2, 0.3],
        limit=5,
        score_threshold=0.5,
    )
    assert results == [{"score": 0.95, "payload": {"id": "doc-1", "text": "hello"}}]
