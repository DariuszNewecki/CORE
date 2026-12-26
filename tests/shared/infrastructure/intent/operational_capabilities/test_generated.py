from __future__ import annotations

from shared.infrastructure.intent.operational_capabilities import (
    OperationalCapabilityTaxonomyError,
)


# ID: dc1cca40-2bf5-4302-b644-5605863a6ea6
def test_OperationalCapabilityTaxonomyError():
    message = "taxonomy could not be loaded"
    error = OperationalCapabilityTaxonomyError(message)

    assert isinstance(error, OperationalCapabilityTaxonomyError)
    assert str(error) == message


from shared.infrastructure.intent.operational_capabilities import FsPatternEntry


# ID: ee221118-a59e-4a7a-bd3d-04382e27d6b9
def test_FsPatternEntry():
    entry = FsPatternEntry(path_pattern="src/**/*.py", modes=("read", "write"))

    assert entry.path_pattern == "src/**/*.py"
    assert entry.modes == ("read", "write")
