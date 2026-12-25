from __future__ import annotations

from shared.infrastructure.principal_binding import PrincipalBinding


# ID: 7b18a2e0-c5fb-47e5-ad4e-e3c5b3adc5fe
def test_PrincipalBinding():
    binding = PrincipalBinding(
        roles_by_uid={1001: "admin", 1002: "viewer"},
        accounts_by_uid={1001: "alice", 1002: "bob"},
    )

    assert binding.role_for(1001) == "admin"
    assert binding.role_for(1002) == "viewer"
    assert binding.role_for(9999) is None
    assert binding.error is None
