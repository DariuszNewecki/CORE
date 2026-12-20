from __future__ import annotations

from shared.models.audit_models import AuditFinding, AuditSeverity, EvidenceClass


# ID: c6f99a8d-0916-4f4a-a63b-e288e67aa99d
def test_AuditFinding_details():
    finding = AuditFinding(
        check_id="CHK-001",
        severity=AuditSeverity.HIGH,
        message="Something suspicious",
        file_path="src/app.py",
        line_number=42,
        context={"foo": "bar"},
        details={"baz": 1},
        evidence_class=EvidenceClass.ATTESTED,
    )

    result = finding.details

    assert isinstance(result, dict)
    assert result == {"foo": "bar", "baz": 1}
    assert result is finding.context
