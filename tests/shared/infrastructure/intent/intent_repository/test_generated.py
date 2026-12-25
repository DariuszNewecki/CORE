from __future__ import annotations

from pathlib import Path

from shared.infrastructure.intent.intent_repository import PolicyRef


# ID: 51475771-a206-466d-8e9a-666c13c6f664
def test_PolicyRef():
    path = Path("/tmp/policies/policy-123.yaml")
    ref = PolicyRef(policy_id="policy-123", path=path)

    assert ref.policy_id == "policy-123"
    assert ref.path == path
