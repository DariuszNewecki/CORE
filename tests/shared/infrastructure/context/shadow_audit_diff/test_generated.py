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
