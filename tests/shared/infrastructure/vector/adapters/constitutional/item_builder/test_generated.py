from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.vector.adapters.constitutional.item_builder import (
    data_to_items,
)


# ID: 35c824dd-7e08-4f6b-8030-fccada03e087
def test_data_to_items():
    file_path = Path("/repo/.intent/rules/auth-policy.md")
    intent_root = Path("/repo/.intent")
    data = {
        "id": "auth-policy",
        "version": "1.2.0",
        "title": "Authentication Policy",
        "content": "some document content",
    }

    fake_chunk = {"text": "some document content", "section": "intro"}
    fake_item = object()

    with (
        patch(
            "shared.infrastructure.vector.adapters.constitutional.item_builder.compute_doc_key",
            return_value="rules/auth-policy",
        ) as mock_compute_key,
        patch(
            "shared.infrastructure.vector.adapters.constitutional.item_builder.chunk_document",
            return_value=[fake_chunk],
        ) as mock_chunk,
        patch(
            "shared.infrastructure.vector.adapters.constitutional.item_builder._chunk_to_item",
            return_value=fake_item,
        ) as mock_chunk_to_item,
    ):
        result = data_to_items(
            data,
            file_path,
            "policy",
            key_root="policies",
            intent_root=intent_root,
        )

    assert result == [fake_item]
    mock_compute_key.assert_called_once_with(
        file_path, key_root="policies", intent_root=intent_root
    )
    mock_chunk.assert_called_once_with(data)
    mock_chunk_to_item.assert_called_once_with(
        chunk=fake_chunk,
        idx=0,
        doc_id="auth-policy",
        doc_key="rules/auth-policy",
        doc_version="1.2.0",
        doc_title="Authentication Policy",
        doc_type="policy",
        file_path=file_path,
    )
