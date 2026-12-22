from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from shared.infrastructure.vector.cognitive_adapter import CognitiveEmbedderAdapter


# ID: 9f9bce57-a034-4ff1-9d16-9aeda8fd1e10
def test_CognitiveEmbedderAdapter_get_embeddings_batch():
    cognitive_service = MagicMock()
    adapter = CognitiveEmbedderAdapter(cognitive_service)

    client = MagicMock()
    expected = [[0.1, 0.2], [0.3, 0.4]]
    client.get_embeddings_batch = AsyncMock(return_value=expected)
    adapter._vectorizer = AsyncMock(return_value=client)

    result = asyncio.run(adapter.get_embeddings_batch(["hello", "world"]))

    assert result == expected
    adapter._vectorizer.assert_awaited_once()
    client.get_embeddings_batch.assert_awaited_once_with(["hello", "world"])


# ID: eee4225b-1505-4528-bb35-762506c383eb
def test_CognitiveEmbedderAdapter_get_embedding():
    service = MagicMock()
    adapter = CognitiveEmbedderAdapter(service)

    mock_client = MagicMock()
    mock_client.get_embedding = AsyncMock(return_value=[0.1, 0.2, 0.3])
    adapter._vectorizer = AsyncMock(return_value=mock_client)

    import asyncio

    result = asyncio.run(adapter.get_embedding("hello world"))

    assert result == [0.1, 0.2, 0.3]
    mock_client.get_embedding.assert_awaited_once_with("hello world")


# ID: f9cbb0f0-ef24-4337-b5dc-011ac2c5e7fa
async def test_CognitiveEmbedderAdapter_model_identity() -> None:
    cognitive_service = MagicMock()
    cognitive_service.get_embed_model_revision = AsyncMock(return_value="rev-123")

    adapter = CognitiveEmbedderAdapter(cognitive_service)
    adapter._client = MagicMock(served_model="text-embedding-3-small")

    model, revision = await adapter.model_identity()

    assert model == "text-embedding-3-small"
    assert revision == "rev-123"
    cognitive_service.get_embed_model_revision.assert_awaited_once()



import pytest


@pytest.mark.asyncio
# ID: adcb3a8e-ffc0-4707-88bc-438966f67a01
async def test_CognitiveEmbedderAdapter():
    cognitive_service = AsyncMock()
    client = AsyncMock()
    client.get_embedding = AsyncMock(return_value=[0.1, 0.2, 0.3])
    client.get_embeddings_batch = AsyncMock(return_value=[[0.1, 0.2, 0.3]])
    client.served_model = "test-model"
    cognitive_service.aget_vectorizer_client = AsyncMock(return_value=client)
    cognitive_service.get_embed_model_revision = AsyncMock(return_value="rev-1")

    adapter = CognitiveEmbedderAdapter(cognitive_service)

    embedding = await adapter.get_embedding("hello world")
    assert embedding == [0.1, 0.2, 0.3]

    batch = await adapter.get_embeddings_batch(["hello world"])
    assert batch == [[0.1, 0.2, 0.3]]

    identity = await adapter.model_identity()
    assert identity == ("test-model", "rev-1")

    cognitive_service.aget_vectorizer_client.assert_awaited_once()
    client.get_embedding.assert_awaited_once_with("hello world")
    client.get_embeddings_batch.assert_awaited_once_with(["hello world"])
