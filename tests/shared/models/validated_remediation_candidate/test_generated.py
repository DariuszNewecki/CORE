from __future__ import annotations

from shared.models.validated_remediation_candidate import CandidateConstructionError


# ID: f2ff12e4-88ef-4a44-92bd-9849cf3c8450
def test_CandidateConstructionError():
    error = CandidateConstructionError("construction failed")
    assert isinstance(error, Exception)
    assert str(error) == "construction failed"
