from __future__ import annotations

from shared.infrastructure.intent.capability_taxonomy import CapabilityTaxonomyError


# ID: ee1db0b7-76d2-4cc0-940f-3995099f2480
def test_CapabilityTaxonomyError():
    message = "taxonomy load failed"
    err = CapabilityTaxonomyError(message)
    assert isinstance(err, Exception)
    assert message in str(err)
