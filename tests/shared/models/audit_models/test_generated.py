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


# ID: 5fe77bc0-a3ae-4047-9472-6f7d1c2a0b79
def test_AuditFinding_as_dict():
    finding = AuditFinding(
        check_id="CHK-001",
        severity="high",
        message="Something went wrong",
        file_path="src/app.py",
        line_number=42,
        context={"foo": "bar"},
        details={"baz": 1},
    )

    result = finding.as_dict()

    assert result["check_id"] == "CHK-001"
    assert result["severity"] == "high"
    assert result["message"] == "Something went wrong"
    assert result["file_path"] == "src/app.py"
    assert result["line_number"] == 42
    assert result["context"] == {"foo": "bar", "baz": 1}
    assert result["details"] == result["context"]
    assert "evidence_class" in result


# ID: c114bd7f-8d0e-40dd-8fa7-24255abc4a0b
def test_AuditFinding() -> None:
    finding = AuditFinding(
        check_id="CHK-001",
        severity="HIGH",
        message="Something went wrong",
        file_path="src/app.py",
        line_number=42,
        context={"foo": "bar"},
        details={"baz": "qux"},
    )

    assert finding.check_id == "CHK-001"
    assert finding.severity == "HIGH"
    assert finding.message == "Something went wrong"
    assert finding.file_path == "src/app.py"
    assert finding.line_number == 42
    assert finding.context["foo"] == "bar"
    assert finding.context["baz"] == "qux"
    assert finding.details == finding.context

    result = finding.as_dict()
    assert result["check_id"] == "CHK-001"
    assert result["message"] == "Something went wrong"
    assert result["context"] == finding.context
    assert result["details"] == finding.context
    assert "evidence_class" in result


# ID: a095387a-62e2-4860-89dc-dd721134d481
def test_is_blocking() -> None:
    result = AuditSeverity.BLOCK.is_blocking
    if callable(result):
        result = result()
    assert result is True


# ID: d428a39b-e8cb-4275-a03a-1888d181a5e3
def test_AuditSeverity():
    # Enum members and their integer values
    assert AuditSeverity.INFO == 1
    assert AuditSeverity.LOW == 2
    assert AuditSeverity.MEDIUM == 3
    assert AuditSeverity.HIGH == 4
    assert AuditSeverity.BLOCK == 5

    # __str__ returns lowercase name
    assert str(AuditSeverity.INFO) == "info"
    assert str(AuditSeverity.BLOCK) == "block"

    # is_blocking is True only for BLOCK
    assert AuditSeverity.BLOCK.is_blocking is True
    for sev in (
        AuditSeverity.INFO,
        AuditSeverity.LOW,
        AuditSeverity.MEDIUM,
        AuditSeverity.HIGH,
    ):
        assert sev.is_blocking is False




# ID: 0b95b2a8-ae02-4637-b5fb-3a25841d3876
def test_EvidenceClass():
    # Enum members exist with expected lowercase string values
    assert EvidenceClass.PROVEN.value == "proven"
    assert EvidenceClass.JUDGED.value == "judged"
    assert EvidenceClass.ATTESTED.value == "attested"

    # str() returns the lowercase value (honesty surface serialization)
    assert str(EvidenceClass.PROVEN) == "proven"
    assert str(EvidenceClass.JUDGED) == "judged"
    assert str(EvidenceClass.ATTESTED) == "attested"

    # Lookup by value round-trips
    assert EvidenceClass("proven") is EvidenceClass.PROVEN
    assert EvidenceClass("judged") is EvidenceClass.JUDGED
    assert EvidenceClass("attested") is EvidenceClass.ATTESTED

    # It is a str-Enum, so members compare equal to their raw values
    assert EvidenceClass.ATTESTED == "attested"
