"""Starting core-admin must not load the vector store client or the MCP SDK.

Together they cost about 2.5 s on every cold CLI start, also for
``code audit --offline``, which needs neither. Commands that use them import
them when they run.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


_SRC = Path(__file__).resolve().parents[2] / "src"

_PROBE = """
import sys
for name in ("qdrant_client", "mcp"):
    sys.modules[name] = None  # any import of them now raises ImportError
sys.path.insert(0, sys.argv[1])
import cli.admin_cli  # noqa: F401
"""


def test_cli_starts_without_qdrant_client_or_mcp() -> None:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, str(_SRC)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-2000:]
