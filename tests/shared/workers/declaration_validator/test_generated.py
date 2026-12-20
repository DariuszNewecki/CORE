from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.workers.declaration_validator import validate_worker_declaration


# ID: 3cfb79a6-e34b-4022-a61b-b07cbe842b3a
def test_validate_worker_declaration():
    declaration = {"worker_phase": "discover", "declaration_name": "demo"}

    mock_validator = MagicMock()
    mock_validator.validate.return_value = None

    with patch(
        "shared.workers.declaration_validator.get_worker_validator",
        return_value=mock_validator,
    ):
        validate_worker_declaration(declaration, source="demo.json")

    mock_validator.validate.assert_called_once_with(declaration)
