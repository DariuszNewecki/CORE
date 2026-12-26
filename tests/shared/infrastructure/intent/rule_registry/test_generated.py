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


from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.rule_registry import get_rule_registry


# ID: 3f832e30-86a8-4988-a066-ea6831d95cf4
def test_get_rule_registry(tmp_path):
    rules_root = tmp_path / "rules"
    rules_root.mkdir()
    rule_file = rules_root / "rule_a.json"
    rule_file.write_text("{}")

    fake_repo = MagicMock()
    fake_repo.root = tmp_path

    # ID: 71c8c047-d722-4d23-98cd-567c2eeaaafa
    def fake_load_rule_file(path: Path, index: dict[str, str]) -> None:
        index["rule_a"] = "rule_a"

    with (
        patch(
            "shared.infrastructure.intent.rule_registry.get_intent_repository",
            return_value=fake_repo,
        ),
        patch(
            "shared.infrastructure.intent.rule_registry._load_rule_file",
            side_effect=fake_load_rule_file,
        ),
    ):
        result = get_rule_registry()

    assert result == {"rule_a": "rule_a"}
