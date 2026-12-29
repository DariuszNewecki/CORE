from __future__ import annotations

from shared.models.remediation import AutoFixablePattern


# ID: 45a8229b-60b7-4ad0-a9d9-c84da3dd35da
def test_AutoFixablePattern():
    pattern = AutoFixablePattern(
        check_id_pattern="SEC001",
        action_handler="auto_fix_security",
        confidence=0.95,
        risk_level="low",
        description="Automatically fixes SEC001 violations",
    )

    assert pattern.check_id_pattern == "SEC001"
    assert pattern.action_handler == "auto_fix_security"
    assert pattern.confidence == 0.95
    assert pattern.risk_level == "low"
    assert pattern.description == "Automatically fixes SEC001 violations"
