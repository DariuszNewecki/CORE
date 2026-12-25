from __future__ import annotations

from pathlib import Path

from shared.infrastructure.intent.intent_repository import PolicyRef


# ID: 51475771-a206-466d-8e9a-666c13c6f664
def test_PolicyRef():
    path = Path("/tmp/policies/policy-123.yaml")
    ref = PolicyRef(policy_id="policy-123", path=path)

    assert ref.policy_id == "policy-123"
    assert ref.path == path


from typing import Any

from shared.infrastructure.intent.intent_repository import RuleRef


# ID: dbdfce1c-10e7-4970-8d2c-ee1974178a73
def test_RuleRef():
    source_path = Path("/tmp/rules/rule-001.yaml")
    content: dict[str, Any] = {"id": "rule-001", "severity": "high", "enabled": True}

    rule_ref = RuleRef(
        rule_id="rule-001",
        policy_id="policy-001",
        source_path=source_path,
        content=content,
        rule_content_hash="abc123def456",
    )

    assert rule_ref.rule_id == "rule-001"
    assert rule_ref.policy_id == "policy-001"
    assert rule_ref.source_path == source_path
    assert rule_ref.source_path == Path("/tmp/rules/rule-001.yaml")
    assert rule_ref.content == {"id": "rule-001", "severity": "high", "enabled": True}
    assert rule_ref.content["severity"] == "high"
    assert rule_ref.rule_content_hash == "abc123def456"
