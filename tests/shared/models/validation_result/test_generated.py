from __future__ import annotations

from shared.models.validation_result import ValidationResult


# ID: a7e4575f-bb18-42aa-9c3d-a61266d6979a
def test_ValidationResult():
    result = ValidationResult(ok=True)

    assert result.ok is True
    assert result.errors == []
    assert result.warnings == []
    assert result.validated_data == {}
    assert result.metadata == {}

    populated = ValidationResult(
        ok=True,
        warnings=["minor issue"],
        validated_data={"key": "value"},
        metadata={"file": "example.py"},
    )

    assert populated.ok is True
    assert populated.errors == []
    assert populated.warnings == ["minor issue"]
    assert populated.validated_data == {"key": "value"}
    assert populated.metadata == {"file": "example.py"}
