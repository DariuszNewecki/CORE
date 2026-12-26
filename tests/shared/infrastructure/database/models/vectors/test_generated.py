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


from shared.infrastructure.database.models.vectors import VectorSyncLog


# ID: d55ee787-f0ac-49c3-94d3-68688dab995c
def test_VectorSyncLog():
    ids = [uuid.uuid4(), uuid.uuid4()]
    log = VectorSyncLog(
        operation="upsert",
        symbol_ids=ids,
        qdrant_collection="symbols",
        success=True,
        error_message=None,
        batch_size=2,
        duration_ms=150,
    )

    assert log.operation == "upsert"
    assert log.symbol_ids == ids
    assert all(isinstance(i, uuid.UUID) for i in log.symbol_ids)
    assert log.qdrant_collection == "symbols"
    assert log.success is True
    assert log.error_message is None
    assert log.batch_size == 2
    assert log.duration_ms == 150
    assert VectorSyncLog.__tablename__ == "vector_sync_log"


from shared.infrastructure.database.models.vectors import RetrievalFeedback


# ID: f8ba566d-3a3b-4ebd-8552-348091c16f0b
def test_RetrievalFeedback():
    task_id = uuid.uuid4()
    symbol_a = uuid.uuid4()
    symbol_b = uuid.uuid4()

    feedback = RetrievalFeedback(
        task_id=task_id,
        query="how does retrieval work",
        retrieved_symbols=[symbol_a, symbol_b],
        actually_used_symbols=[symbol_a],
        retrieval_quality=4,
        notes="good results",
    )

    assert feedback.task_id == task_id
    assert feedback.query == "how does retrieval work"
    assert feedback.retrieved_symbols == [symbol_a, symbol_b]
    assert feedback.actually_used_symbols == [symbol_a]
    assert feedback.retrieval_quality == 4
    assert feedback.notes == "good results"

    assert RetrievalFeedback.__tablename__ == "retrieval_feedback"
    assert RetrievalFeedback.__table_args__ == ({"schema": "core"},)

    # Defaults / server-side columns are not set until flush
    assert isinstance(feedback.id, (uuid.UUID, type(None)))
    assert feedback.created_at is None
