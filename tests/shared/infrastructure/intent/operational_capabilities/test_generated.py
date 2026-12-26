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
