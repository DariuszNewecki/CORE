from __future__ import annotations


# ID: 71aadb1b-9806-4ac5-834c-82aafd034f8f
def test_RootedRepository(tmp_path):
    from shared.infrastructure.rooted_repository import RootedRepository

    repo = RootedRepository()
    repo._root = tmp_path

    assert repo.root == tmp_path

    resolved = repo.resolve_rel("subdir/file.txt")
    assert resolved == (tmp_path / "subdir" / "file.txt").resolve()


from pathlib import Path

from shared.infrastructure.rooted_repository import RootedRepository


# ID: 8e2950d4-3295-4829-b6be-903f57e4292d
def test_RootedRepository_root():
    repo = RootedRepository.__new__(RootedRepository)
    repo._root = Path("/tmp/some-root")

    result = repo.root

    assert result == Path("/tmp/some-root")


# ID: aa9d1760-52d0-48b4-8d7a-a959f24bdca0
def test_resolve_rel(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    repo = RootedRepository.__new__(RootedRepository)
    repo._root = root.resolve()

    resolved = repo.resolve_rel("subdir/file.txt")

    assert resolved == (root / "subdir" / "file.txt").resolve()
    assert resolved.is_relative_to(root.resolve())
