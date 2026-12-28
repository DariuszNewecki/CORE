from __future__ import annotations


# ID: 71aadb1b-9806-4ac5-834c-82aafd034f8f
def test_RootedRepository(tmp_path):
    from shared.infrastructure.rooted_repository import RootedRepository

    repo = RootedRepository()
    repo._root = tmp_path

    assert repo.root == tmp_path

    resolved = repo.resolve_rel("subdir/file.txt")
    assert resolved == (tmp_path / "subdir" / "file.txt").resolve()
