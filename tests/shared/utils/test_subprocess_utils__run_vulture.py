"""``run_vulture`` runs vulture through the running interpreter.

core-runtime 3.4.0 called ``vulture`` by name, so an engine started from an
un-activated venv (CI's ``<venv>/bin/core-admin``, pipx, uvx) failed
purity.no_dead_code with "No such file or directory: 'vulture'" although
vulture was installed next to it.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from shared.utils.subprocess_utils import run_vulture


def test_runs_vulture_with_this_interpreter(monkeypatch, tmp_path: Path) -> None:
    seen: dict = {}

    async def _fake(cmd, cwd=None, **_kwargs):
        seen["cmd"] = cmd
        return None

    monkeypatch.setattr("shared.utils.subprocess_utils.run_command_async", _fake)
    asyncio.run(run_vulture("src/", tmp_path, ignore_names=["x"]))
    assert seen["cmd"][:3] == [sys.executable, "-m", "vulture"]
    assert seen["cmd"][3:] == ["src/", "--min-confidence", "80", "--ignore-names", "x"]


def test_finds_vulture_without_it_on_path(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("def used():\n    return 1\n\nused()\n")
    monkeypatch.setenv("PATH", str(tmp_path))
    result = asyncio.run(run_vulture("m.py", tmp_path))
    assert result.returncode == 0, result.stderr
