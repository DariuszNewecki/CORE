from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.intent_validator import validate_intent_tree


# ID: aad7a084-0d89-4525-a09f-21997960595e
def test_validate_intent_tree(tmp_path: Path):
    intent_root = tmp_path / ".intent"
    meta_root = intent_root / "META"
    meta_root.mkdir(parents=True)

    # Create required schema files
    (meta_root / "intent_tree.schema.json").write_text("{}")
    (meta_root / "rule_document.schema.json").write_text("{}")
    (meta_root / "data_contract.schema.json").write_text("{}")
    (meta_root / "enums.json").write_text("{}")

    # Create a document with valid schema reference declared in the document itself
    doc = intent_root / "rules" / "example.json"
    doc.parent.mkdir(parents=True)
    doc.write_text('{"$schema": "META/rule_document.schema.json", "name": "example"}')

    with (
        patch(
            "shared.infrastructure.intent.intent_validator._load_json",
            side_effect=lambda path: (
                {"$schema": "META/rule_document.schema.json", "name": "example"}
                if Path(path).name == "example.json"
                else {}
            ),
        ),
        patch(
            "shared.infrastructure.intent.intent_validator._check_schema_is_valid",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.intent.intent_validator.Draft7Validator"
        ) as mock_validator,
        patch(
            "shared.infrastructure.intent.intent_validator.registry_with_retrieve",
            return_value=MagicMock(),
        ),
    ):
        mock_validator.return_value.validate = MagicMock()
        report = validate_intent_tree(intent_root, strict=True)

    assert report.errors == []
    assert report.warnings == []
    assert report.documents_validated == 1


from shared.infrastructure.intent.intent_validator import ValidationReport


# ID: a76b6eed-b3d9-4ae3-9756-be0ecfb46072
def test_ValidationReport():
    report = ValidationReport(
        schemas_loaded=3,
        documents_validated=5,
        errors=[],
        warnings=["minor warning"],
    )

    assert report.schemas_loaded == 3
    assert report.documents_validated == 5
    assert report.errors == []
    assert report.warnings == ["minor warning"]
