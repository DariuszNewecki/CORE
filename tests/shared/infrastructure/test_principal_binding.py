# tests/shared/infrastructure/test_principal_binding.py
"""Principal binding loader: fail closed on every defect (ADR-132 D10.2)."""

from __future__ import annotations

import os
import pwd
from pathlib import Path

import pytest

from shared.infrastructure.principal_binding import (
    GOVERNOR,
    SEPARATED,
    SOLO,
    load_principal_binding,
)


ME = os.getuid()
MY_ACCOUNT = pwd.getpwuid(ME).pw_name
# A separated host: CORE runs as another account than the governor's.
OTHER_SERVICE = ME + 1


def _write(tmp_path: Path, text: str, mode: int = 0o644) -> Path:
    tmp_path.chmod(0o755)
    path = tmp_path / "principals.yaml"
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def test_binds_account_to_governor(tmp_path: Path) -> None:
    path = _write(tmp_path, f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n")
    binding = load_principal_binding(
        path, trusted_owner_uid=ME, service_uid=OTHER_SERVICE
    )
    assert binding.error is None
    assert binding.mode == SEPARATED
    assert binding.role_for(ME) == GOVERNOR
    assert binding.accounts_by_uid[ME] == MY_ACCOUNT


def test_missing_file_binds_nobody(tmp_path: Path) -> None:
    binding = load_principal_binding(tmp_path / "absent.yaml", trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "does not exist" in binding.error


def test_untrusted_owner_binds_nobody(tmp_path: Path) -> None:
    path = _write(tmp_path, f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n")
    binding = load_principal_binding(path)  # deployment default: root only
    assert binding.role_for(ME) is None
    assert binding.error and "owned by uid" in binding.error


@pytest.mark.parametrize("mode", [0o664, 0o646])
def test_group_or_world_writable_file_binds_nobody(tmp_path: Path, mode: int) -> None:
    path = _write(tmp_path, f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n", mode)
    binding = load_principal_binding(path, trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "writable" in binding.error


def test_writable_directory_binds_nobody(tmp_path: Path) -> None:
    path = _write(tmp_path, f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n")
    tmp_path.chmod(0o775)
    binding = load_principal_binding(path, trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "writable" in binding.error


@pytest.mark.parametrize(
    "text",
    [
        "not: [valid\n",
        "- a list\n",
        "principals: []\n",
        f"principals:\n  {MY_ACCOUNT}: governor\n",
        f"principals:\n  {MY_ACCOUNT}: 7\n",
        "principals:\n  no-such-account-xyz: principal.governor\n",
    ],
)
def test_malformed_binding_binds_nobody(tmp_path: Path, text: str) -> None:
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error


def test_two_governors_bind_nobody(tmp_path: Path) -> None:
    text = f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n  root: {GOVERNOR}\n"
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "more than one" in binding.error


def test_non_governor_role_is_bound_as_written(tmp_path: Path) -> None:
    text = f"principals:\n  {MY_ACCOUNT}: principal.operator\n"
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) == "principal.operator"


def _solo(account: str = MY_ACCOUNT) -> str:
    return f"mode: solo\nprincipals:\n  '{account}': {GOVERNOR}\n"


def test_solo_file_binds_the_account_core_runs_as(tmp_path: Path) -> None:
    binding = load_principal_binding(_write(tmp_path, _solo()), trusted_owner_uid=ME)
    assert binding.error is None
    assert binding.mode == SOLO
    assert binding.role_for(ME) == GOVERNOR


def test_without_the_solo_line_the_service_account_is_never_governor(
    tmp_path: Path,
) -> None:
    text = f"principals:\n  {MY_ACCOUNT}: {GOVERNOR}\n"
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "mode: solo" in binding.error


def test_solo_file_naming_another_account_binds_nobody(tmp_path: Path) -> None:
    binding = load_principal_binding(
        _write(tmp_path, _solo()), trusted_owner_uid=ME, service_uid=OTHER_SERVICE
    )
    assert binding.role_for(ME) is None
    assert binding.error and "exactly one account" in binding.error


def test_solo_file_with_a_second_account_binds_nobody(tmp_path: Path) -> None:
    text = _solo() + "  root: principal.producer\n"
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "exactly one account" in binding.error


@pytest.mark.parametrize("mode", ["Solo", "true", "[solo]", "platform", "''", "null"])
def test_unknown_mode_binds_nobody(tmp_path: Path, mode: str) -> None:
    text = _solo().replace("mode: solo", f"mode: {mode}")
    binding = load_principal_binding(_write(tmp_path, text), trusted_owner_uid=ME)
    assert binding.role_for(ME) is None
    assert binding.error and "unknown mode" in binding.error


def test_solo_file_not_owned_by_root_binds_nobody(tmp_path: Path) -> None:
    """The deployment default: a file the user could write switches nothing on."""
    if ME == 0:
        pytest.skip("running as root")
    binding = load_principal_binding(_write(tmp_path, _solo()))
    assert binding.role_for(ME) is None
    assert binding.error and "owned by uid" in binding.error
