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


from unittest.mock import MagicMock


# ID: 20b48656-3a8a-4156-93f0-362dc838dd21
def test_PrincipalBinding_role_for():
    binding = MagicMock(spec=PrincipalBinding)
    binding.roles_by_uid = {42: "admin"}

    result = PrincipalBinding.role_for(binding, 42)

    assert result == "admin"
