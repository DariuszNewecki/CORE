from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: d20415c1-b97b-4353-bd98-4e289d839842
def test_load_governed_text_paths():
    from shared.infrastructure.intent.governed_text import load_governed_text_paths

    yaml_content = """
governed_text:
  paths:
    - .intent/
    - docs/
    - specs/
"""
    mock_repo = MagicMock()
    mock_repo.load_text.return_value = yaml_content

    with patch(
        "shared.infrastructure.intent.governed_text.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_governed_text_paths()

    assert result == (".intent/", "docs/", "specs/")
    mock_repo.load_text.assert_called_once_with(
        "enforcement/config/governance_paths.yaml"
    )
