from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.bundled_prompts import bundled_prompts_root


# ID: e0c9ad84-98e5-4c8e-8180-6ee469beabbb
def test_bundled_prompts_root():
    fake_traversable = MagicMock(name="prompts_root")
    with patch(
        "shared.infrastructure.bundled_prompts.importlib.resources.files",
        return_value=fake_traversable,
    ) as mock_files:
        result = bundled_prompts_root()

    mock_files.assert_called_once_with("shared._prompts")
    assert result is fake_traversable
