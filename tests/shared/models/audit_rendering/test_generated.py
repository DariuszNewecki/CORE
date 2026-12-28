from __future__ import annotations

from unittest.mock import MagicMock

from shared.models.audit_rendering import SeverityGroup


# ID: 68dd1143-44c9-4122-b2b7-648a7a5e1341
def test_SeverityGroup():
    from shared.models.audit_rendering import AuditSeverity

    finding_one = MagicMock()
    finding_two = MagicMock()
    findings = (finding_one, finding_two)

    group = SeverityGroup(severity=AuditSeverity.HIGH, findings=findings)

    assert group.severity == AuditSeverity.HIGH
    assert group.findings == findings
    assert group.count == 2
    assert group.count == len(group.findings)


# ID: bb3cd13c-e324-4f2d-82ec-fdd605361a42
def test_SeverityGroup_count():
    group = SeverityGroup(severity="high", findings=[object(), object(), object()])
    result = group.count
    assert result == 3


from shared.models.audit_rendering import get_severity_style


# ID: d018b7df-490d-45b7-865b-df88c80461cb
def test_get_severity_style():
    from shared.models.audit_rendering import AuditSeverity

    assert get_severity_style(AuditSeverity.BLOCK) == "bold red"
    assert get_severity_style(AuditSeverity.HIGH) == "bold yellow"
    assert get_severity_style(AuditSeverity.INFO) == "cyan"


from shared.models.audit_rendering import is_not_evaluated


# ID: 31f6a133-14ab-43b9-83c2-2fbde1a37cf0
def test_is_not_evaluated():
    class _Finding:
        def __init__(self, context):
            self.context = context

    assert is_not_evaluated(_Finding({"finding_type": "ENFORCEMENT_FAILURE"})) is True
    assert (
        is_not_evaluated(_Finding({"finding_type": "ENFORCEMENT_UNAVAILABLE"})) is True
    )
    assert is_not_evaluated(_Finding({"finding_type": "CONTENT_NOT_EVALUATED"})) is True
    assert is_not_evaluated(_Finding({"finding_type": "POLICY_VIOLATION"})) is False
    assert is_not_evaluated(_Finding({})) is False
    assert is_not_evaluated(_Finding("not-a-dict")) is False
