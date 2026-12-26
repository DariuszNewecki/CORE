from __future__ import annotations

import uuid


# ID: 2cdac1e5-3f5b-4b13-af94-f3637f970479
def test_SymbolVectorLink():
    from shared.infrastructure.database.models.vectors import SymbolVectorLink

    symbol_id = uuid.uuid4()
    vector_id = uuid.uuid4()

    link = SymbolVectorLink(
        symbol_id=symbol_id,
        vector_id=vector_id,
        embedding_model="text-embedding-3-small",
        embedding_version=1,
    )

    assert link.symbol_id == symbol_id
    assert link.vector_id == vector_id
    assert link.embedding_model == "text-embedding-3-small"
    assert link.embedding_version == 1
    assert SymbolVectorLink.__tablename__ == "symbol_vector_links"
    assert SymbolVectorLink.__table_args__ == ({"schema": "core"},)
