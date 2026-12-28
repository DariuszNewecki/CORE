from __future__ import annotations

from shared.models.embedding_payload import EmbeddingPayload


# ID: 8df4b4fd-d9cc-4a37-8cbd-6d1a39f5ca85
def test_EmbeddingPayload():
    payload = EmbeddingPayload(
        source_path="src/app/main.py",
        source_type="code",
        chunk_id="app.main.handle_request",
        content_sha256="a" * 64,
        model="text-embedding-3-small",
        model_rev=None,
        dim=1536,
        created_at="2024-01-01T00:00:00Z",
        language="python",
        symbol="app.main.handle_request",
        capability_tags=["http", "request"],
        text="def handle_request(): ...",
    )

    assert payload.source_path == "src/app/main.py"
    assert payload.source_type == "code"
    assert payload.chunk_id == "app.main.handle_request"
    assert payload.content_sha256 == "a" * 64
    assert payload.model == "text-embedding-3-small"
    assert payload.model_rev is None
    assert payload.dim == 1536
    assert payload.created_at == "2024-01-01T00:00:00Z"
    assert payload.language == "python"
    assert payload.symbol == "app.main.handle_request"
    assert payload.capability_tags == ["http", "request"]
    assert payload.text == "def handle_request(): ..."
