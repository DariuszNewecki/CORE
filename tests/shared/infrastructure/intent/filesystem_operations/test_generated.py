from __future__ import annotations

from shared.infrastructure.intent.filesystem_operations import (
    FilesystemOperationTaxonomyError,
)


# ID: 913b3a67-b17a-4b6c-9f1b-f1380e8aef16
def test_FilesystemOperationTaxonomyError():
    message = "Failed to load filesystem-operation taxonomy"

    error = FilesystemOperationTaxonomyError(message)

    assert isinstance(error, FilesystemOperationTaxonomyError)
    assert isinstance(error, Exception)
    assert str(error) == message
    assert error.args == (message,)


from shared.infrastructure.intent.filesystem_operations import FsOperationEntry


# ID: 7d20605d-b76b-4cd7-920a-11426969270e
def test_FsOperationEntry():
    entry = FsOperationEntry(
        name="read_text",
        op_class="read",
        match="pathlib.Path.read_text",
        namespace="pathlib_path",
    )

    assert entry.name == "read_text"
    assert entry.op_class == "read"
    assert entry.match == "pathlib.Path.read_text"
    assert entry.namespace == "pathlib_path"
    assert entry.predicate is None

    watched_entry = FsOperationEntry(
        name="open",
        op_class="write",
        match="builtins.open",
        namespace="watched",
        predicate="is_write_mode",
    )
    assert watched_entry.predicate == "is_write_mode"


from unittest.mock import MagicMock

from shared.infrastructure.intent.filesystem_operations import FsOperationTaxonomy


# ID: 188703fc-3515-4890-8b96-b031f2d80709
def test_FsOperationTaxonomy():
    entry_a = MagicMock(name="entry_a")
    entry_b = MagicMock(name="entry_b")
    entry_c = MagicMock(name="entry_c")

    taxonomy = FsOperationTaxonomy(
        pathlib_path=frozenset({entry_a, entry_b}),
        watched=frozenset({entry_b, entry_c}),
        python_version="3.11",
    )

    result = taxonomy.all_entries

    assert isinstance(result, frozenset)
    assert result == frozenset({entry_a, entry_b, entry_c})
    assert taxonomy.python_version == "3.11"


from pathlib import Path
from unittest.mock import patch

from shared.infrastructure.intent.filesystem_operations import (
    load_filesystem_operations,
)


# ID: ce94fef3-c627-4c6a-a36f-92b8a65acb77
def test_load_filesystem_operations(tmp_path: Path):
    repo_root = tmp_path

    document = {
        "python_version": " 3.11 ",
        "operations": {
            "pathlib_path": [],
            "watched": [],
        },
    }

    fake_entries = MagicMock(name="entries")
    fake_taxonomy = MagicMock(name="FsOperationTaxonomy")

    with (
        patch(
            "shared.infrastructure.intent.filesystem_operations._load_fs_audit_op_class_enum",
            return_value=frozenset({"read"}),
        ) as mock_enum,
        patch(
            "shared.infrastructure.intent.filesystem_operations._load_document",
            return_value=document,
        ) as mock_doc,
        patch(
            "shared.infrastructure.intent.filesystem_operations._parse_block",
            return_value=fake_entries,
        ) as mock_parse,
        patch(
            "shared.infrastructure.intent.filesystem_operations.FsOperationTaxonomy",
            return_value=fake_taxonomy,
        ) as mock_taxonomy_cls,
    ):
        result = load_filesystem_operations(repo_root=repo_root)

    mock_enum.assert_called_once_with(repo_root.resolve())
    mock_doc.assert_called_once_with(repo_root.resolve())
    assert mock_parse.call_count == 2
    mock_taxonomy_cls.assert_called_once_with(
        pathlib_path=fake_entries,
        watched=fake_entries,
        python_version="3.11",
    )
    assert result is fake_taxonomy
