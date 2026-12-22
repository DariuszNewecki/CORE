from __future__ import annotations

from shared.models.vector_models import IndexResult


# ID: f81f7f0f-9251-49e9-a022-744c2b4c70d8
def test_IndexResult():
    result = IndexResult(item_id="item-123", point_id=42, vector_dim=768)

    assert result.item_id == "item-123"
    assert result.point_id == 42
    assert result.vector_dim == 768
