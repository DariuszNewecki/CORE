from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from shared.infrastructure.vector.adapters.specs_adapter import SpecsAdapter


# ID: ed7f6742-8175-49bd-8b43-4650172641c4
def test_SpecsAdapter():
    mock_repo = MagicMock()
    mock_repo.root = Path("/repo/.specs")

    abs_path = Path("/repo/.specs/papers/example.md")
    mock_repo.list_files.return_value = [abs_path]
    mock_repo.load_text.return_value = "# Title\n\nSome spec content."

    adapter = SpecsAdapter(specs_repository=mock_repo)
    assert adapter.specs_repo is mock_repo

    items = adapter.docs_to_items(subdir="papers")

    mock_repo.list_files.assert_called_once_with(subdir="papers", suffix=".md")
    mock_repo.load_text.assert_called_once_with(Path("papers/example.md"))

    assert len(items) == 1
    item = items[0]
    assert item.item_id == "papers/example.md:0"
    assert item.text == "# Title\n\nSome spec content."
    assert item.payload["doc_id"] == "papers/example.md"
    assert item.payload["doc_type"] == "specs"
    assert item.payload["source"] == "specs"
    assert item.payload["source_path"] == ".specs/papers/example.md"
    assert item.payload["section"] == "example"


from unittest.mock import patch


# ID: 38a4ec2d-b80b-42de-b4ba-c7c3e316f370
def test_SpecsAdapter_docs_to_items():
    specs_root = Path("/repo/.specs")
    doc_path = specs_root / "papers" / "example.md"

    mock_repo = MagicMock()
    mock_repo.root = specs_root
    mock_repo.list_files.return_value = [doc_path]
    mock_repo.load_text.return_value = "# Example\n\nSome spec content."

    adapter = SpecsAdapter(specs_repository=mock_repo)

    built_items = [MagicMock(), MagicMock()]
    with patch.object(
        adapter, "_build_items_for_file", return_value=built_items
    ) as mock_build:
        items = adapter.docs_to_items(subdir="papers")

    assert items == built_items
    mock_repo.list_files.assert_called_once_with(subdir="papers", suffix=".md")
    mock_repo.load_text.assert_called_once_with(Path("papers/example.md"))
    mock_build.assert_called_once_with(
        "papers/example.md",
        Path("papers/example.md"),
        "# Example\n\nSome spec content.",
    )
