from __future__ import annotations

from shared.infrastructure.context.shadow_audit_diff import FindingRef


# ID: 90980b6c-60d5-462f-9371-7e8d1551f0ab
def test_FindingRef():
    ref = FindingRef(
        check_id="SHADOW-001",
        severity="high",
        file_path="src/app/main.py",
        line_number=42,
        message="Shadow discrepancy detected",
    )

    assert ref.check_id == "SHADOW-001"
    assert ref.severity == "high"
    assert ref.file_path == "src/app/main.py"
    assert ref.line_number == 42
    assert ref.message == "Shadow discrepancy detected"

    ref_without_location = FindingRef(
        check_id="SHADOW-002",
        severity="low",
        file_path=None,
        line_number=None,
        message="No location info",
    )

    assert ref_without_location.file_path is None
    assert ref_without_location.line_number is None


from shared.infrastructure.context.shadow_audit_diff import ShadowAuditDiff


# ID: 7d227022-818d-416b-96f9-2c450366694d
def test_ShadowAuditDiff():
    disk_findings = [
        {
            "check_id": "C-001",
            "severity": "high",
            "message": "existing violation",
            "file_path": "a.py",
            "line_number": 10,
        },
        {
            "check_id": "C-002",
            "severity": "low",
            "message": "resolved violation",
            "file_path": "b.py",
            "line_number": 20,
        },
    ]
    shadow_findings = [
        {
            "check_id": "C-001",
            "severity": "high",
            "message": "existing violation",
            "file_path": "a.py",
            "line_number": 10,
        },
        {
            "check_id": "C-003",
            "severity": "medium",
            "message": "new violation",
            "file_path": "c.py",
            "line_number": 30,
        },
    ]

    diff = ShadowAuditDiff(disk_findings, shadow_findings)

    new_refs = diff.new_findings()
    assert len(new_refs) == 1
    assert new_refs[0].check_id == "C-003"
    assert new_refs[0].file_path == "c.py"
    assert new_refs[0].line_number == 30
    assert new_refs[0].severity == "medium"
    assert new_refs[0].message == "new violation"

    resolved_refs = diff.resolved_findings()
    assert len(resolved_refs) == 1
    assert resolved_refs[0].check_id == "C-002"
    assert resolved_refs[0].file_path == "b.py"
    assert resolved_refs[0].line_number == 20


# ID: 47a1644a-7ab4-4656-a171-143f96dfa23a
def test_ShadowAuditDiff_new_findings():
    disk_findings = [
        {
            "rule_id": "R1",
            "file_path": "a.py",
            "line_number": 10,
            "message": "existing violation",
        },
    ]
    shadow_findings = [
        {
            "rule_id": "R1",
            "file_path": "a.py",
            "line_number": 10,
            "message": "existing violation",
        },
        {
            "rule_id": "R2",
            "file_path": "b.py",
            "line_number": 20,
            "message": "new violation",
        },
    ]

    diff = ShadowAuditDiff(disk_findings, shadow_findings)
    result = diff.new_findings()

    assert len(result) == 1


# ID: 99b2161e-4ec8-480f-8641-9e62e78fb7ba
def test_ShadowAuditDiff_resolved_findings():
    disk_finding = {
        "fingerprint": "abc123",
        "id": "a",
        "file": "x.py",
        "line": 1,
        "rule": "R1",
    }
    diff = ShadowAuditDiff([disk_finding], [])

    resolved = diff.resolved_findings()

    assert len(resolved) == 1
