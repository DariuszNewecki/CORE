from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.bundled_packs import bundled_packs_root


# ID: 63c05365-d085-441b-a7d9-b8df456eb587
def test_bundled_packs_root():
    fake_traversable = MagicMock(name="packs_traversable")
    with patch(
        "shared.infrastructure.bundled_packs.importlib.resources.files",
        return_value=fake_traversable,
    ) as mock_files:
        result = bundled_packs_root()

    mock_files.assert_called_once_with("shared._packs")
    assert result is fake_traversable
