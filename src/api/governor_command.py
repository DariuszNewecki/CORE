# src/api/governor_command.py
"""The command line with which the governor closes an inbox item.

It works as pasted, from any folder and any account's shell: it names the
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
    # Not resolved: the service runs through a link to the live release, and
    # the release behind it goes away with a later one.
    program = Path(sys.executable).parent / "core-admin"
    socket = os.environ.get(GOVERNOR_UDS_ENV, "").strip()
    where = f"CORE_API_URL={shlex.quote('unix://' + socket)} " if socket else ""
    return (
        f"{where}{shlex.quote(str(program))} workers resolve {entry_id}"
        ' --reason "closed by the governor"'
    )
