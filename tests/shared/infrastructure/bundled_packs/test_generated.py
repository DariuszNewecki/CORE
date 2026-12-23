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


from contextlib import contextmanager
from pathlib import Path

from shared.infrastructure.bundled_packs import bundled_packs_as_path


# ID: 05c236c6-3c61-4b7b-9ae6-9d280f9b05e0
def test_bundled_packs_as_path():
    fake_dir = Path("/tmp/fake_bundled_packs")

    @contextmanager
    # ID: eccfd572-76a0-45bf-adc5-248b8acc008c
    def fake_as_file(resource):
        yield fake_dir

    fake_root = MagicMock()

    with (
        patch(
            "shared.infrastructure.bundled_packs.importlib.resources.as_file",
            side_effect=fake_as_file,
        ) as mock_as_file,
        patch(
            "shared.infrastructure.bundled_packs.bundled_packs_root",
            return_value=fake_root,
        ) as mock_root,
    ):
        with bundled_packs_as_path() as yielded_path:
            assert yielded_path == fake_dir

        mock_root.assert_called_once_with()
        mock_as_file.assert_called_once_with(fake_root)



from shared.infrastructure.bundled_packs import pack_registry_dir


# ID: 43ee6827-9b46-45ef-8083-8087e92aee29
def test_pack_registry_dir(tmp_path):
    repo_root = Path(tmp_path)
    packs_dir = repo_root / "packs"
    packs_dir.mkdir()

    with pack_registry_dir(repo_root) as result:
        assert result == packs_dir
