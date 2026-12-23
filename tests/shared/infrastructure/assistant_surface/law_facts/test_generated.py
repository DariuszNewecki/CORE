from __future__ import annotations

from shared.infrastructure.assistant_surface.law_facts import Source


# ID: 3eae6d76-ea8c-4fd2-8cd9-5a6f2a4b54d5
def test_Source():
    source = Source(path="docs/adr/0133.md", locator="ADR-133")
    result = source.as_dict()
    assert result == {"path": "docs/adr/0133.md", "locator": "ADR-133"}

    default_source = Source(path="rules/budget.yaml")
    assert default_source.as_dict() == {"path": "rules/budget.yaml", "locator": None}
