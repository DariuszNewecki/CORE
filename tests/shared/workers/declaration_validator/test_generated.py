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


import shared.workers.declaration_validator as dv
from shared.workers.declaration_validator import reset_worker_validator_cache


# ID: bdc36d0e-4412-4924-b9fe-1621d04222fc
def test_reset_worker_validator_cache(monkeypatch):
    # ID: 72e1746b-dff2-42d0-a26c-009bf4a37c82
    class Sentinel:
        pass

    sentinel = Sentinel()
    monkeypatch.setattr(dv, "_VALIDATOR_CACHE", sentinel, raising=False)

    reset_worker_validator_cache()

    assert dv._VALIDATOR_CACHE is None



from shared.workers.declaration_validator import get_worker_validator


# ID: 73ebe887-625e-4ac6-8fd9-c1b75e31ac8f
def test_get_worker_validator():
    mock_validator = MagicMock(name="Draft7Validator")
    with patch(
        "shared.workers.declaration_validator._build_validator",
        return_value=mock_validator,
    ) as mock_build:
        with patch("shared.workers.declaration_validator._VALIDATOR_CACHE", None):
            result = get_worker_validator()

    assert result is mock_validator
    mock_build.assert_called_once()
