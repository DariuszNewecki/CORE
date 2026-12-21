from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.tools.policy_vectorizer import PolicyVectorizer


@pytest.mark.asyncio
# ID: b0f2cc0d-0ae2-44ca-a6b1-4ea6bafe9fd8
async def test_PolicyVectorizer_search_policies():
    repo_root = Path("/tmp/repo")
    cognitive_service = MagicMock()
    qdrant_service = MagicMock()

    vectorizer = PolicyVectorizer(
        repo_root=repo_root,
        cognitive_service=cognitive_service,
        qdrant_service=qdrant_service,
    )

    expected_results = [
        {"id": "1", "score": 0.95, "payload": {"text": "policy chunk 1"}},
        {"id": "2", "score": 0.87, "payload": {"text": "policy chunk 2"}},
    ]

    mock_service_instance = MagicMock()
    mock_service_instance.query = AsyncMock(return_value=expected_results)

    with patch(
        "shared.tools.policy_vectorizer.VectorIndexService",
        return_value=mock_service_instance,
    ) as mock_service_cls:
        results = await vectorizer.search_policies("data retention", limit=2)

    mock_service_cls.assert_called_once_with(
        qdrant_service=qdrant_service,
        collection_name="core_policies",
        embedder=vectorizer.embedder,
    )
    mock_service_instance.query.assert_awaited_once_with("data retention", limit=2)
    assert results == expected_results
