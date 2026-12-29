from __future__ import annotations

from shared.models.capability_models import CapabilityMeta


# ID: 665c7ae1-d3bf-4127-ab28-28af606a42bd
def test_CapabilityMeta():
    meta = CapabilityMeta(key="user.read")

    assert meta.key == "user.read"
    assert meta.domain is None
    assert meta.owner is None

    populated = CapabilityMeta(key="user.write", domain="identity", owner="team-auth")

    assert populated.key == "user.write"
    assert populated.domain == "identity"
    assert populated.owner == "team-auth"
