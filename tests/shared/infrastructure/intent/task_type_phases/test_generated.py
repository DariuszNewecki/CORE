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


from shared.infrastructure.intent.task_type_phases import resolve_phase


# ID: d48cfb64-3c22-4896-a481-80d490591619
def test_resolve_phase():
    config = {
        "mapping": {
            "bug_fix": "execution",
            "feature": "design",
        },
        "default_phase": "execution",
    }

    assert resolve_phase("bug_fix", config=config) == "execution"
    assert resolve_phase("feature", config=config) == "design"

    # Unknown task types fall back to config's default_phase
    assert resolve_phase("unknown_task", config=config) == "execution"

    # When config is omitted, the loader supplies it
    with patch(
        "shared.infrastructure.intent.task_type_phases.load_task_type_phases",
        return_value=config,
    ) as mock_loader:
        assert resolve_phase("feature") == "design"
        mock_loader.assert_called_once()


from shared.infrastructure.intent.task_type_phases import allowed_task_types


# ID: a287a9cf-c466-43f2-b06b-fd7eb2531b59
def test_allowed_task_types():
    config = {"mapping": {"feature": {}, "bugfix": {}, "refactor": {}}}
    result = allowed_task_types(config)
    assert result == frozenset({"feature", "bugfix", "refactor"})
    assert isinstance(result, frozenset)
