from __future__ import annotations

from shared.infrastructure.assistant_surface.law_facts import Source


# ID: 3eae6d76-ea8c-4fd2-8cd9-5a6f2a4b54d5
def test_Source():
    source = Source(path="docs/adr/0133.md", locator="ADR-133")
    result = source.as_dict()
    assert result == {"path": "docs/adr/0133.md", "locator": "ADR-133"}

    default_source = Source(path="rules/budget.yaml")
    assert default_source.as_dict() == {"path": "rules/budget.yaml", "locator": None}


from unittest.mock import MagicMock


# ID: 00318f96-f4b7-4ca1-b2ba-757db2f4df0d
def test_Source_as_dict():
    source = MagicMock(spec=Source)
    source.path = "laws/section_1.md"
    source.locator = "line:10"

    result = Source.as_dict(source)

    assert result == {"path": "laws/section_1.md", "locator": "line:10"}


from shared.infrastructure.assistant_surface.law_facts import Answer


# ID: d887275d-09a0-4272-98c2-c2c5ec131d86
def test_Answer():
    source = MagicMock()
    source.as_dict.return_value = {"id": "src-1", "title": "Law 101"}

    answer = Answer(
        question="What is the filing deadline?",
        fact_class="deadline",
        answer={"value": "30 days"},
        sources=(source,),
        limits=("does not cover extensions",),
    )

    result = answer.as_dict()

    assert result == {
        "question": "What is the filing deadline?",
        "class": "deadline",
        "answer": {"value": "30 days"},
        "sources": [{"id": "src-1", "title": "Law 101"}],
        "limits": ["does not cover extensions"],
    }
    source.as_dict.assert_called_once()





# ID: 41368779-1a1e-416a-add6-a5e96f8a2bbc
def test_Answer_as_dict():
    source = MagicMock()
    source.as_dict.return_value = {
        "title": "Civil Code",
        "url": "https://example.test/code",
    }

    answer = Answer(
        question="What is the limitation period?",
        fact_class="statute",
        answer="Three years.",
        sources=[source],
        limits=["not legal advice"],
    )

    result = answer.as_dict()

    assert result == {
        "question": "What is the limitation period?",
        "class": "statute",
        "answer": "Three years.",
        "sources": [{"title": "Civil Code", "url": "https://example.test/code"}],
        "limits": ["not legal advice"],
    }
    source.as_dict.assert_called_once_with()
