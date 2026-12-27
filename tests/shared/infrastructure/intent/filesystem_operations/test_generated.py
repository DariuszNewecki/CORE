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
