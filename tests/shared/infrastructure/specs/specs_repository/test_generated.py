from __future__ import annotations

from unittest.mock import patch

from shared.infrastructure.specs.specs_repository import get_specs_repository


# ID: 80cf71fa-4403-489a-98b6-cb0e4a8750ef
def test_get_specs_repository():
    sentinel = object()
    with (
        patch(
            "shared.infrastructure.specs.specs_repository._specs_repo_instance", None
        ),
        patch(
            "shared.infrastructure.specs.specs_repository.SpecsRepository",
            return_value=sentinel,
        ) as ctor,
    ):
        result = get_specs_repository()
        assert result is sentinel
        ctor.assert_called_once_with()
        # Subsequent calls return the same cached instance without re-constructing.
        assert get_specs_repository() is sentinel
        ctor.assert_called_once()


from pathlib import Path

from shared.infrastructure.specs.specs_repository import SpecsRepository


# ID: d191df44-79cf-4263-b39c-1b8665eb7c79
def test_specs_repository_list_files(tmp_path: Path):
    (tmp_path / "b.md").write_text("b")
    (tmp_path / "a.md").write_text("a")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "c.md").write_text("c")
    (tmp_path / "skip.txt").write_text("skip")

    repo = SpecsRepository()
    repo._root = tmp_path

    result = repo.list_files()

    assert result == sorted([tmp_path / "a.md", tmp_path / "b.md", nested / "c.md"])
    assert all(isinstance(p, Path) for p in result)


from unittest.mock import MagicMock


# ID: b9025855-4fa1-4469-b49d-ba195d77498f
def test_SpecsRepository_load_text():
    repo = object.__new__(SpecsRepository)
    fake_root = Path("/tmp/fake_specs")
    repo._root = fake_root

    expected_file = MagicMock(spec=Path)
    expected_file.exists.return_value = True
    expected_file.read_text.return_value = "# Hello"

    with patch.object(repo, "resolve_rel", return_value=expected_file) as mock_resolve:
        result = repo.load_text("artifact.md")

    assert result == "# Hello"
    mock_resolve.assert_called_once_with("artifact.md")
    expected_file.exists.assert_called_once_with()
    expected_file.read_text.assert_called_once_with(encoding="utf-8", errors="ignore")
