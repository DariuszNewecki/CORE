from __future__ import annotations

from shared.infrastructure.intent.vocabulary_projection import VocabularyTerm


# ID: 1497c700-cfc3-4e51-aacc-9c609d54508c
def test_VocabularyTerm() -> None:
    term = VocabularyTerm(
        term="manifestation",
        definition="An event or process of becoming visible or evident.",
        not_="not the philosophical concept of materialization of ideas",
        aliases=("appearance", "emergence"),
        see_also=("evidence", "signal"),
    )

    assert term.term == "manifestation"
    assert term.definition.startswith("An event")
    assert "materialization" in term.not_
    assert term.aliases == ("appearance", "emergence")
    assert term.see_also == ("evidence", "signal")


from shared.infrastructure.intent.vocabulary_projection import VocabularyProjection


# ID: 19af1efe-5f83-47b9-b388-5b65eb71a106
def test_VocabularyProjection():
    term = object()
    projection = VocabularyProjection(
        terms=(term,),
        drift_detected=False,
        state="healthy",
        source_hash="abc123",
    )

    assert projection.terms == (term,)
    assert projection.drift_detected is False
    assert projection.state == "healthy"
    assert projection.source_hash == "abc123"


from shared.infrastructure.intent.vocabulary_projection import VocabularyProjectionError


# ID: c12530e6-d8da-441d-ae1f-bbb8faf36196
def test_VocabularyProjectionError():
    error = VocabularyProjectionError(state="broken", reason="projection failed")

    assert error.state == "broken"
    assert error.reason == "projection failed"


import json
from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.intent.vocabulary_projection import (
    load_vocabulary_projection,
)


# ID: 2a19b19c-ab08-4d62-8104-32afdac414e4
def test_load_vocabulary_projection(tmp_path: Path):
    meta_dir = tmp_path / ".intent" / "META"
    meta_dir.mkdir(parents=True, exist_ok=True)

    instance = {
        "metadata": {"source_hash": "abc123"},
        "terms": [
            {
                "term": "widget",
                "definition": "a small gadget",
                "not": "a large machine",
                "aliases": ["gadget"],
                "see_also": ["sprocket"],
            }
        ],
    }
    schema = {"type": "object"}

    (meta_dir / "vocabulary.json").write_text(json.dumps(instance), encoding="utf-8")
    (meta_dir / "vocabulary.schema.json").write_text(
        json.dumps(schema), encoding="utf-8"
    )

    with patch(
        "shared.infrastructure.intent.vocabulary_projection._validate_schema",
        return_value=None,
    ):
        result = load_vocabulary_projection(repo_root=tmp_path)

    assert result.state == "healthy"
    assert result.drift_detected is False
    assert result.source_hash == "abc123"
    assert len(result.terms) == 1
    term = result.terms[0]
    assert term.term == "widget"
    assert term.definition == "a small gadget"
    assert term.not_ == "a large machine"
    assert term.aliases == ("gadget",)
    assert term.see_also == ("sprocket",)
