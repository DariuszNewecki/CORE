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


from unittest.mock import patch

from shared.infrastructure.principal_binding import load_principal_binding


# ID: 98b6d19d-b070-4601-8a79-eafb63d0e8c5
def test_load_principal_binding(tmp_path):
    """Happy path: valid principals.yaml with one governor is loaded."""
    binding_file = tmp_path / "principals.yaml"
    binding_file.write_text(
        "mode: solo-separated\n"
        "principals:\n"
        "  alice: principal.governor\n"
        "  bob: principal.user\n",
        encoding="utf-8",
    )

    # ID: 03795ee7-400b-45b5-9a20-deacd5d9d25c
    def fake_getpwnam(account):
        if account == "alice":
            return MagicMock(pw_uid=1001)
        if account == "bob":
            return MagicMock(pw_uid=1002)
        raise KeyError(account)

    with (
        patch("pwd.getpwnam", side_effect=fake_getpwnam),
        patch(
            "shared.infrastructure.principal_binding._custody_problem",
            return_value=None,
        ),
        patch(
            "shared.infrastructure.principal_binding._mode_problem", return_value=None
        ),
        patch("os.getuid", return_value=1002),
    ):
        binding = load_principal_binding(
            path=binding_file, trusted_owner_uid=0, service_uid=1002
        )

    assert binding.roles_by_uid == {
        1001: "principal.governor",
        1002: "principal.user",
    }
    assert binding.accounts_by_uid == {1001: "alice", 1002: "bob"}
    assert binding.mode == "solo-separated"
