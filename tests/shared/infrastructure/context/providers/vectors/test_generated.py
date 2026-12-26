from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.infrastructure.context.providers.vectors import VectorProvider


@pytest.mark.asyncio
# ID: 69cb095b-799e-448d-867d-f9792fdfc3c9
async def test_VectorProvider():
    qdrant = MagicMock()
    hit = MagicMock()
    hit.score = 0.87
    hit.payload = {
        "file_path": "src/app/main.py",
        "section": "main",
        "item_id": "chunk-1",
        "chunk_type": "function",
        "artifact_type": "code",
    }
    qdrant.search = AsyncMock(return_value=[hit])

    cognitive = MagicMock()
    cognitive.get_embedding_for_code = AsyncMock(return_value=[0.1, 0.2, 0.3])

    provider = VectorProvider(qdrant_client=qdrant, cognitive_service=cognitive)

    results = await provider.search_similar(
        "how does main work", top_k=5, collection="core-code"
    )

    cognitive.get_embedding_for_code.assert_awaited_once_with("how does main work")
    qdrant.search.assert_awaited_once_with(
        collection_name="core-code",
        query_vector=[0.1, 0.2, 0.3],
        limit=5,
    )

    assert len(results) == 1
    item = results[0]
    assert item["name"] == "main"
    assert item["path"] == "src/app/main.py"
    assert item["item_type"] == "semantic_match"
    assert item["score"] == 0.87
    assert item["source"] == "vector_search"
    assert item["symbol_path"] == "main"
    assert item["metadata"]["chunk_id"] == "chunk-1"
    assert item["metadata"]["chunk_type"] == "function"
    assert item["metadata"]["artifact_type"] == "code"


import pytest


@pytest.mark.asyncio
# ID: 3cfa6d7c-6e50-4cf2-9a35-b857079aa325
async def test_VectorProvider_search_similar():
    qdrant_client = MagicMock()
    cognitive_service = MagicMock()
    cognitive_service.get_embedding_for_code = AsyncMock(return_value=[0.1, 0.2, 0.3])

    provider = VectorProvider(
        qdrant_client=qdrant_client,
        cognitive_service=cognitive_service,
    )
    provider.search_by_embedding = AsyncMock(
        return_value=[{"id": "abc", "score": 0.99, "payload": {"text": "hello"}}]
    )

    results = await provider.search_similar(
        "hello world", top_k=5, collection="core-code"
    )

    cognitive_service.get_embedding_for_code.assert_awaited_once_with("hello world")
    provider.search_by_embedding.assert_awaited_once_with(
        [0.1, 0.2, 0.3], 5, "core-code"
    )
    assert results == [{"id": "abc", "score": 0.99, "payload": {"text": "hello"}}]


import pytest


@pytest.mark.asyncio
# ID: 0f2b5b97-189b-40c9-a955-082cb679fa19
async def test_VectorProvider_search_by_embedding():
    hit = MagicMock()
    hit.score = 0.92
    hit.payload = {"file": "a.py"}

    qdrant = MagicMock()
    qdrant.search = AsyncMock(return_value=[hit])

    provider = VectorProvider(qdrant_client=qdrant)
    provider._format_hit = MagicMock(
        return_value={"score": 0.92, "payload": {"file": "a.py"}}
    )

    result = await provider.search_by_embedding(
        embedding=[0.1, 0.2, 0.3],
        top_k=3,
        collection="core-code",
    )

    qdrant.search.assert_awaited_once_with(
        collection_name="core-code",
        query_vector=[0.1, 0.2, 0.3],
        limit=3,
    )
    provider._format_hit.assert_called_once_with(
        {"score": 0.92, "payload": {"file": "a.py"}}
    )
    assert result == [{"score": 0.92, "payload": {"file": "a.py"}}]
