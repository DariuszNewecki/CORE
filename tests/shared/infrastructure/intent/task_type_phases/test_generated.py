from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: f1137d53-6adc-44a0-9f50-5c60af8d9579
def test_load_task_type_phases():
    from shared.infrastructure.intent.task_type_phases import load_task_type_phases

    expected_config = {
        "default_phase": "execution",
        "mapping": {
            "code_generation": "execution",
            "test_generation": "audit",
        },
    }

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "enforcement/config/task_type_phases.yaml"
    mock_repo.load_document.return_value = expected_config

    with (
        patch(
            "shared.infrastructure.intent.intent_repository.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.task_type_phases._validate_config"
        ) as mock_validate,
    ):
        result = load_task_type_phases()

    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/task_type_phases.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "enforcement/config/task_type_phases.yaml"
    )
    mock_validate.assert_called_once_with(expected_config)
    assert result == expected_config
