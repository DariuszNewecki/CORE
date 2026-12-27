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
