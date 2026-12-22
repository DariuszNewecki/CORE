from __future__ import annotations

from pathlib import Path

from shared.path_utils import get_repo_root


# ID: 09443447-253e-4896-9b8b-5a355489f865
def test_get_repo_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / ".intent").mkdir()

    nested = root / "a" / "b" / "c"
    nested.mkdir(parents=True)

    assert get_repo_root(start_dir=nested) == root


from unittest.mock import patch

from shared.path_utils import copy_tree


# ID: 38fc1cee-4462-41d7-a507-b27860a6daec
def test_copy_tree(tmp_path: Path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()

    # Create a file in src and an excluded directory
    (src / "file.txt").write_text("hello")
    excluded = src / ".git"
    excluded.mkdir()
    (excluded / "config").write_text("data")

    nested = src / "sub"
    nested.mkdir()
    (nested / "nested.txt").write_text("world")

    with patch("shared.path_utils.copy_file") as mock_copy_file:
        copy_tree(src, dst)

    assert dst.exists()
    assert dst.is_dir()
    assert not (dst / ".git").exists()

    copied_sources = [call.args[0] for call in mock_copy_file.call_args_list]
    assert (src / "file.txt") in copied_sources
    assert (nested / "nested.txt") in copied_sources
    assert len(copied_sources) == 2



from shared.path_utils import copy_file


# ID: 36af61ae-b8b6-42e3-b20d-d5cc8c656ac3
def test_copy_file(tmp_path):
    src = tmp_path / "src.txt"
    src.write_bytes(b"hello world")
    dst = tmp_path / "nested" / "dir" / "dst.txt"

    copy_file(src, dst)

    assert dst.exists()
    assert dst.read_bytes() == b"hello world"
