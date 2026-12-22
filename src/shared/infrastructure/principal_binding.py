# src/shared/infrastructure/principal_binding.py
"""
Principal binding loader: OS account -> principal role (ADR-068 Layer 2).

ADR-132 D10.2: for a local caller, the binding from OS account to principal
role lives in a deployment file outside the repository
(``/etc/core/principals.yaml``), owned by root and not writable by the
services account or the coding assistant. A binding the assistant could
edit would bind nothing, so the file's custody is checked here, not
assumed.

Fail-closed by design: a missing, unreadable, malformed or badly-owned file
yields an empty binding carrying the reason. Nobody is ``principal.governor``
under an empty binding. The loader never raises and never falls back to a
permissive default.

File shape on a host with one OS account per role (``solo-separated``, the
default when no mode is written)::

    principals:
      core-darek: principal.governor
      core-claude: principal.producer

File shape on a single-account installation (``solo``, ADR-068 D4), written
by ``install-core.sh`` in one sudo step::

    mode: solo
    principals:
      alice: principal.governor

This file is the only switch for solo mode (governor 2026-12-22, #1609):
never ``.intent/``, an environment variable or a request. In solo mode the
one principal is the account CORE itself runs as. In the other mode that
account is never the governor. A file that says anything else binds nobody.

Keys are OS account names, resolved to uids at load time. ADR-068: at most
one account is bound to ``principal.governor``, the Governor's account in
the register (``.intent/taxonomies/principal_roles.yaml``, amendment
2026-10-15): ``core-darek``, which holds no host administration.
"""

from __future__ import annotations

import os
import pwd
import stat
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from shared.logger import getLogger


logger = getLogger(__name__)

PRINCIPAL_BINDING_PATH = Path("/etc/core/principals.yaml")
GOVERNOR = "principal.governor"
PRODUCER = "principal.producer"
SOLO = "solo"
SEPARATED = "solo-separated"


@dataclass(frozen=True)
# ID: a403e5de-b662-4cda-933a-dcf23ca694d4
class PrincipalBinding:
    """uid -> principal role, or empty with the reason it is empty."""

    roles_by_uid: dict[int, str] = field(default_factory=dict)
    accounts_by_uid: dict[int, str] = field(default_factory=dict)
    error: str | None = None
    mode: str = SEPARATED

    # ID: 875e0c60-78bc-487c-9d27-3269174c53c5
    def role_for(self, uid: int) -> str | None:
        """The principal role bound to *uid*, or None."""
        return self.roles_by_uid.get(uid)


def _refuse(reason: str) -> PrincipalBinding:
    logger.warning("Principal binding unavailable (fail closed): %s", reason)
    return PrincipalBinding(error=reason)


def _custody_problem(path: Path, trusted_owner_uid: int) -> str | None:
    """Why *path* (or its directory) is not trustworthy custody, or None."""
    for target in (path, path.parent):
        st = target.stat()
        if st.st_uid != trusted_owner_uid:
            return f"{target} is owned by uid {st.st_uid}, not {trusted_owner_uid}"
        if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            return f"{target} is writable by group or others"
    return None


def _mode_problem(
    mode: str, roles_by_uid: dict[int, str], service_uid: int
) -> str | None:
    """Why the bound accounts do not fit *mode*, or None."""
    if mode == SOLO:
        if roles_by_uid != {service_uid: GOVERNOR}:
            return (
                f"mode {SOLO} binds exactly one account, the one CORE runs as "
                f"(uid {service_uid}), to {GOVERNOR}"
            )
    elif roles_by_uid.get(service_uid) == GOVERNOR:
        return (
            f"the account CORE runs as (uid {service_uid}) is bound to {GOVERNOR}; "
            f"only a file that says 'mode: {SOLO}' may do that"
        )
    return None


# ID: 2796b734-192b-4a75-896c-fa2270829ea4
def load_principal_binding(
    path: Path = PRINCIPAL_BINDING_PATH,
    *,
    trusted_owner_uid: int = 0,
    service_uid: int | None = None,
) -> PrincipalBinding:
    """Load the binding at *path*; on any problem return an empty binding.

    *trusted_owner_uid* is the only owner accepted for the file and its
    directory: root in deployment. *service_uid* is the account CORE runs as,
    this process's own when not given. Tests pass their own.
    """
    try:
        if not path.is_file():
            return _refuse(f"{path} does not exist")
        problem = _custody_problem(path, trusted_owner_uid)
        if problem:
            return _refuse(problem)
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return _refuse(f"cannot read {path}: {exc}")

    if not isinstance(document, dict) or not isinstance(
        document.get("principals"), dict
    ):
        return _refuse(f"{path}: expected a top-level 'principals:' mapping")

    mode = document.get("mode", SEPARATED)
    if mode not in (SOLO, SEPARATED):
        return _refuse(f"{path}: unknown mode {mode!r}")

    roles_by_uid: dict[int, str] = {}
    accounts_by_uid: dict[int, str] = {}
    for account, role in document["principals"].items():
        if not isinstance(account, str) or not isinstance(role, str):
            return _refuse(f"{path}: entries must be 'account: principal.<role>'")
        if not role.startswith("principal."):
            return _refuse(f"{path}: {account!r} has non-principal role {role!r}")
        try:
            uid = pwd.getpwnam(account).pw_uid
        except KeyError:
            return _refuse(f"{path}: no OS account named {account!r}")
        roles_by_uid[uid] = role
        accounts_by_uid[uid] = account

    governors = [uid for uid, role in roles_by_uid.items() if role == GOVERNOR]
    if len(governors) > 1:
        return _refuse(f"{path}: more than one account bound to {GOVERNOR}")

    problem = _mode_problem(
        mode, roles_by_uid, os.getuid() if service_uid is None else service_uid
    )
    if problem:
        return _refuse(f"{path}: {problem}")

    return PrincipalBinding(
        roles_by_uid=roles_by_uid, accounts_by_uid=accounts_by_uid, mode=mode
    )
