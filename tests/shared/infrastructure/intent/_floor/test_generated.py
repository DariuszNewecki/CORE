from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from shared.infrastructure.intent._floor import resolve_floor_path


# ID: 4ef54e8e-9fd5-4477-8ddf-c4fea2023d21
def test_resolve_floor_path(tmp_path: Path) -> None:
    target = tmp_path / "machinery.txt"
    target.write_text("floor")

    fake_files = MagicMock()
    fake_files.joinpath.return_value = MagicMock(__str__=lambda self: str(target))

    with patch(
        "shared.infrastructure.intent._floor.importlib.resources.files",
        return_value=fake_files,
    ):
        result = resolve_floor_path(".intent/machinery.txt")

    fake_files.joinpath.assert_called_once_with("machinery.txt")
    assert result == target
