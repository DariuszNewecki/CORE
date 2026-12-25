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
