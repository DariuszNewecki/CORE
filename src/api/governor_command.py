# src/api/governor_command.py
"""The command lines with which the governor closes or approves an item.

They work as pasted, from any folder and any account's shell: each names its
program by its full path and the socket this API listens on. The governor's
account has neither CORE's program on its PATH nor the socket in its profile.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path


# Set by ``api.serve`` from its --uds option.
GOVERNOR_UDS_ENV = "CORE_API_UDS"


# ID: 791f7c2d-5207-4e8d-9dfe-0a06c92a4bbc
def close_command(entry_id: str) -> str:
    """Close *entry_id*, and every other row of its subject."""
    return (
        f"{_program('core-admin')} workers resolve {entry_id}"
        ' --reason "closed by the governor"'
    )


# ID: d1ce0b26-35aa-42dc-841c-40b4cbc6c965
def approve_command(proposal_id: str) -> str | None:
    """Approve *proposal_id*. None where core-cli, which brings the program
    ``core``, is not installed beside CORE."""
    if not _path("core").exists():
        return None
    return f"{_program('core')} proposals approve {shlex.quote(proposal_id)}"


def _path(name: str) -> Path:
    # Not resolved: the service runs through a link to the live release, and
    # the release behind it goes away with a later one.
    return Path(sys.executable).parent / name


def _program(name: str) -> str:
    """The program by its full path, told on which socket this API listens."""
    socket = os.environ.get(GOVERNOR_UDS_ENV, "").strip()
    where = f"CORE_API_URL={shlex.quote('unix://' + socket)} " if socket else ""
    return f"{where}{shlex.quote(str(_path(name)))}"
