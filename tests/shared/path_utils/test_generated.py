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
