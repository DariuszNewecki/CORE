from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.operational_config import load_operational_config


# ID: c4b5afe9-c8a7-4432-ac39-b2d12a9406fd
def test_load_operational_config():
    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "enforcement/config/operational_config.yaml"
    mock_repo.load_document.return_value = {}

    expected_config = MagicMock()

    with (
        patch(
            "shared.infrastructure.intent.operational_config.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.operational_config._load_from_sec",
            return_value=expected_config,
        ) as mock_load_from_sec,
    ):
        result = load_operational_config()

    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/operational_config.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "enforcement/config/operational_config.yaml"
    )
    assert mock_load_from_sec.call_args[0][0] == {}
    assert result is expected_config
