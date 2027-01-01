# tests/body/services/test_consequence_log_rule.py
"""The chain of a proposal shows the rule its findings carry."""

from __future__ import annotations

import pytest

from body.services.consequence_log_service import _rule_of


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        ({"rule": "a.rule", "file_path": "src/a.py"}, "a.rule"),
        ({"rule_id": "an.older.row"}, "an.older.row"),
        ({}, None),
        (None, None),
    ],
)
def test_rule_of_a_finding(payload: dict | None, rule: str | None) -> None:
    assert _rule_of(payload) == rule
