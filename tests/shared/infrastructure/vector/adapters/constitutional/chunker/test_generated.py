from __future__ import annotations

from shared.infrastructure.vector.adapters.constitutional.chunker import chunk_document


# ID: 8a3ffe46-40aa-4899-8573-7edb462c2ffa
def test_chunk_document():
    data = {
        "title": "Purity Standard",
        "purpose": "Ensure architectural purity across all layers.",
        "philosophy": "Clean layers, clear boundaries.",
        "requirements": {},
        "rules": [],
        "validation_rules": [],
        "examples": {},
    }

    chunks = chunk_document(data)

    assert isinstance(chunks, list)
    assert len(chunks) == 2
    assert chunks[0]["section_type"] == "purpose"
    assert chunks[0]["section_path"] == "purpose"
    assert (
        chunks[0]["content"]
        == "Purity Standard\n\nEnsure architectural purity across all layers."
    )
    assert chunks[1]["section_type"] == "philosophy"
    assert chunks[1]["section_path"] == "philosophy"
    assert chunks[1]["content"] == "Clean layers, clear boundaries."
