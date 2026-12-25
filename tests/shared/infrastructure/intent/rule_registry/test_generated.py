from __future__ import annotations

from shared.infrastructure.intent.rule_registry import rule_requires_enforcement_mapping


# ID: 68d1d419-c4f9-405d-84db-e0ee0d9e0fab
def test_rule_requires_enforcement_mapping():
    # A non-advisory enforcement tier requires a mapping.
    assert rule_requires_enforcement_mapping({"enforcement": "strict"}) is True
    assert rule_requires_enforcement_mapping({"enforcement": "blocking"}) is True

    # An advisory rule does not require a mapping.
    assert rule_requires_enforcement_mapping({"enforcement": "advisory"}) is False

    # Fail-closed: missing or unrecognised enforcement still requires a mapping.
    assert rule_requires_enforcement_mapping({}) is True
    assert rule_requires_enforcement_mapping({"enforcement": None}) is True
