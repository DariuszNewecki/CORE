"""#1610 -- the full runtime is Linux only; install-core.sh says so and stops.

Governor identity comes from SO_PEERCRED, which macOS does not have. Driven
like test_install_core_llm.py, with a fake uname.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from tests.infra.test_install_core_llm import REPO, _run, _workspace


def _on(tmp_path: Path, system: str) -> Path:
    ws = _workspace(tmp_path)
    uname = tmp_path / "bin" / "uname"
    uname.write_text(f"#!/bin/bash\necho {system}\n", "utf-8")
    uname.chmod(0o755)
    return ws


@pytest.mark.parametrize("system", ["Darwin", "FreeBSD", "MINGW64_NT-10.0"])
@pytest.mark.parametrize(
    "args",
    [(), ("--bare", "--db-url", "postgresql://u@h/d", "--qdrant-url", "http://h:1")],
    ids=["docker", "bare"],
)
def test_another_system_is_refused_before_anything_changes(
    tmp_path: Path, system: str, args: tuple[str, ...]
) -> None:
    ws = _on(tmp_path, system)
    before = sorted(ws.rglob("*"))
    code, out, calls = _run(ws, *args)
    assert code == 1
    assert "runs on Linux only" in out
    assert system in out
    assert calls == []
    assert sorted(ws.rglob("*")) == before


def test_help_works_on_every_system(tmp_path: Path) -> None:
    code, out, _ = _run(_on(tmp_path, "Darwin"), "--help")
    assert code == 0
    assert "install-core.sh" in out


def test_linux_installs(tmp_path: Path) -> None:
    code, out, _ = _run(_on(tmp_path, "Linux"))
    assert code == 0, out


def test_the_package_claims_linux_only() -> None:
    project = tomllib.loads((REPO / "pyproject.toml").read_text("utf-8"))["project"]
    systems = [c for c in project["classifiers"] if c.startswith("Operating System")]
    assert systems == ["Operating System :: POSIX :: Linux"]
