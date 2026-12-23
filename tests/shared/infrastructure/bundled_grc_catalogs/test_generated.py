from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.bundled_grc_catalogs import bundled_grc_catalogs_dir


# ID: d2155335-8a51-4779-a052-a02449e95207
def test_bundled_grc_catalogs_dir():
    fake_dir = MagicMock(spec=Path)
    fake_dir.is_dir.return_value = True

    with patch(
        "shared.infrastructure.bundled_grc_catalogs.importlib.resources.files",
        return_value=fake_dir,
    ) as mock_files:
        result = bundled_grc_catalogs_dir()

    mock_files.assert_called_once_with("shared._grc_catalogs")
    fake_dir.is_dir.assert_called_once_with()
    assert result is fake_dir
