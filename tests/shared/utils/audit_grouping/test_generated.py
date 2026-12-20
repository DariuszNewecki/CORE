from __future__ import annotations

from unittest.mock import MagicMock

from shared.utils.audit_grouping import get_max_severity


# ID: ec3d2ef6-a036-4009-be43-f66bcedb061c
def test_get_max_severity() -> None:
    from shared.utils.audit_grouping import SEVERITY_ORDER

    severities = list(SEVERITY_ORDER.keys())
    high = severities[1]
    low = severities[3]
    block = severities[0]

    low_group = MagicMock()
    low_group.severity = low
    low_group.count = 3

    high_group = MagicMock()
    high_group.severity = high
    high_group.count = 1

    empty_block_group = MagicMock()
    empty_block_group.severity = block
    empty_block_group.count = 0

    assert get_max_severity([low_group, high_group, empty_block_group]) == high
    assert get_max_severity([]) is None
    assert get_max_severity([empty_block_group]) is None



from shared.utils.audit_grouping import group_findings


# ID: a2a7f9bc-64c8-4598-887d-3819b14f3fbf
def test_group_findings():
    # ID: 9d45ba3b-f18a-427f-90a5-c728ed861dc3
    class FakeSeverity:
        BLOCK = "block"
        HIGH = "high"
        MEDIUM = "medium"
        LOW = "low"
        INFO = "info"

    # ID: ee8c039f-0ca9-4ec7-9b46-a18c1446c3aa
    class FakeFinding:
        def __init__(self, severity):
            self.severity = severity

    findings = [
        FakeFinding(FakeSeverity.INFO),
        FakeFinding(FakeSeverity.BLOCK),
        FakeFinding(FakeSeverity.MEDIUM),
        FakeFinding(FakeSeverity.BLOCK),
    ]

    groups = group_findings(findings)

    # Verify grouping by severity occurs (one group per distinct severity)
    severities = [group.severity for group in groups]
    assert set(severities) == {
        FakeSeverity.BLOCK,
        FakeSeverity.MEDIUM,
        FakeSeverity.INFO,
    }
    assert len(groups) == 3

    # Verify findings are preserved within each group
    by_severity = {group.severity: group.findings for group in groups}
    assert len(by_severity[FakeSeverity.BLOCK]) == 2
    assert len(by_severity[FakeSeverity.MEDIUM]) == 1
    assert len(by_severity[FakeSeverity.INFO]) == 1
