from __future__ import annotations

from shared.infrastructure.validation.yaml_validator import validate_yaml_code


# ID: 67085095-b5fc-4b66-a72c-8e86618f5dff
def test_validate_yaml_code():
    code = "key: value\nlist:\n  - one\n  - two\n"

    result_code, violations = validate_yaml_code(code)

    assert result_code == code
    assert violations == []
