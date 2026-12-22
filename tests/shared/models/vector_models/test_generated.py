from __future__ import annotations

from shared.models.vector_models import IndexResult


# ID: f81f7f0f-9251-49e9-a022-744c2b4c70d8
def test_IndexResult():
    result = IndexResult(item_id="item-123", point_id=42, vector_dim=768)

    assert result.item_id == "item-123"
    assert result.point_id == 42
    assert result.vector_dim == 768


from shared.models.vector_models import VectorizableItem


# ID: a36211a8-7026-418d-9639-9ea8a79492cd
def test_VectorizableItem():
    item = VectorizableItem(
        item_id="doc-123",
        text="Hello, world!",
        payload={"source": "unit-test", "lang": "en"},
    )

    assert item.item_id == "doc-123"
    assert item.text == "Hello, world!"
    assert item.payload == {"source": "unit-test", "lang": "en"}
    assert isinstance(item.payload, dict)
