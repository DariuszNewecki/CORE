from __future__ import annotations

from shared.models.validated_remediation_candidate import CandidateConstructionError


# ID: f2ff12e4-88ef-4a44-92bd-9849cf3c8450
def test_CandidateConstructionError():
    error = CandidateConstructionError("construction failed")
    assert isinstance(error, Exception)
    assert str(error) == "construction failed"


from datetime import UTC, datetime

from shared.models.validated_remediation_candidate import (
    _CONSTRUCTOR_TOKEN,
    ValidatedRemediationCandidate,
)


# ID: f988d4a2-1837-44e6-b201-4eb1bae8e8fc
def test_ValidatedRemediationCandidate():
    created_at = datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    candidate = ValidatedRemediationCandidate(
        candidate_id="cand-123",
        patch="--- a/foo.py\n+++ b/foo.py\n@@ -1 +1 @@\n-old\n+new\n",
        patch_digest="abc123digest",
        production_set=["foo.py"],
        validated_base_sha="deadbeef1234567890",
        validation_checks=["pytest", "ruff"],
        validation_results={"pytest": True, "ruff": True},
        finding_ids=["finding-1"],
        rule_ids=["rule-1"],
        created_at=created_at,
        _construction_token=_CONSTRUCTOR_TOKEN,
    )

    assert candidate.candidate_id == "cand-123"
    assert candidate.patch_digest == "abc123digest"
    assert candidate.production_set == ["foo.py"]
    assert candidate.validated_base_sha == "deadbeef1234567890"
    assert candidate.validation_checks == ["pytest", "ruff"]
    assert candidate.validation_results == {"pytest": True, "ruff": True}
    assert candidate.finding_ids == ["finding-1"]
    assert candidate.rule_ids == ["rule-1"]
    assert candidate.created_at == created_at
    assert candidate.isolation is None
    assert candidate.isolation_note is None
