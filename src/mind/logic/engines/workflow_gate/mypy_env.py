# src/mind/logic/engines/workflow_gate/mypy_env.py

"""Run mypy against the audited project's own Python environment.

A bare ``mypy`` from PATH analyses imports against the site-packages of the
interpreter mypy itself is installed in. When that is not the project's
environment (a system mypy in /usr/local/bin, while CORE runs from a venv),
every third-party import reads ``import-not-found`` and the gate turned an
environment fault into hundreds of BLOCK findings.

Two parts:

- ``mypy_args`` points mypy at the project's interpreter with
  ``--python-executable``, so any mypy resolves imports in the project's
  environment (removes the cause).
- ``environment_gaps`` reads mypy's output for modules the project
  declares as dependencies (pyproject.toml) that its environment still
  cannot provide: a dependency or stub package that is not installed. A gate that sees any cannot tell a real violation from a
  missing package: the caller reports it as ENFORCEMENT_UNAVAILABLE, never
  as a proven violation.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path
from typing import Any


# "Cannot find implementation or library stub for module named "typer"  [import-not-found]"
# "Library stubs not installed for "yaml"  [import-untyped]"
_MISSING_MODULE = re.compile(
    r"(?:Cannot find implementation or library stub for module named"
    r'|Library stubs not installed for) "(?P<module>[^"]+)"'
)

# mypy exits 2 on a fatal error (bad config, a plugin it cannot import, a
# crash): it produced no verdict about the code.
MYPY_FATAL_EXIT = 2


# ID: 3b0f5f0e-8f1d-4c55-9d2a-6c1f0b7e4a91
def project_python(repo_root: Path | str | None) -> str:
    """The interpreter whose environment holds the project's dependencies.

    The project's own ``.venv`` (in ``repo_root``, else the working
    directory, where the tools run) when it has one; otherwise the interpreter
    running CORE, which is the environment CORE and the project were
    installed into (``make install``, ``pip install core-runtime``, CI).
    """
    venv = _root(repo_root) / ".venv"
    for candidate in (venv / "bin" / "python", venv / "Scripts" / "python.exe"):
        if candidate.is_file():
            return str(candidate)
    return sys.executable


# ID: 8e2c4d71-5a3b-4f0e-b6d9-2f7a1c9e0d34
def mypy_args(cmd: list[str], repo_root: Path | str | None) -> list[str]:
    """``cmd`` with ``--python-executable`` set to the project's interpreter.

    ``cmd[0]`` must be mypy. An explicit ``--python-executable`` already in
    ``cmd`` is kept.
    """
    if any(a.startswith("--python-executable") for a in cmd):
        return list(cmd)
    return [cmd[0], "--python-executable", project_python(repo_root), *cmd[1:]]


def _root(repo_root: Path | str | None) -> Path:
    """The directory the tools run in: ``repo_root``, else the working directory."""
    return Path(repo_root) if repo_root is not None else Path.cwd()


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(requirement: str) -> str:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    return m.group(1) if m else ""


def _declared_distributions(repo_root: Path | str | None) -> set[str]:
    """Normalized names of every distribution the project's pyproject declares.

    Reads PEP 621 dependencies and optional-dependencies, PEP 735
    dependency-groups, and Poetry's dependencies and groups. A project
    without a readable pyproject.toml declares nothing.
    """
    try:
        data = tomllib.loads((_root(repo_root) / "pyproject.toml").read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return set()

    names: set[str] = set()
    project = data.get("project", {})
    requirements: list[Any] = list(project.get("dependencies", []))
    for group in project.get("optional-dependencies", {}).values():
        requirements.extend(group)
    for group in data.get("dependency-groups", {}).values():
        requirements.extend(group)
    names.update(_requirement_name(r) for r in requirements if isinstance(r, str))

    poetry = data.get("tool", {}).get("poetry", {})
    names.update(poetry.get("dependencies", {}))
    for group in poetry.get("group", {}).values():
        names.update(group.get("dependencies", {}))

    declared = {_normalize(n) for n in names if n and n.lower() != "python"}
    # A stub package ("types-PyYAML") stands for the module it types.
    declared.update(d.removeprefix("types-") for d in list(declared))
    return declared


def _is_declared(module: str, declared: set[str]) -> bool:
    """True if a declared distribution plausibly provides ``module``.

    Import and distribution names often differ only by a prefix or suffix
    (yaml / PyYAML, dotenv / python-dotenv, google / google-genai). A
    module this misses keeps being reported as a violation, as before.
    """
    top = _normalize(module.split(".")[0])
    return any(
        d == top or d == f"py{top}" or d.endswith(f"-{top}") or d.startswith(f"{top}-")
        for d in declared
    )


# ID: c47a9e12-0b6f-4d38-a1e5-7d2b8f3c6e05
def environment_gaps(output: str, repo_root: Path | str | None) -> list[str]:
    """Declared dependencies mypy could not find in the project's environment.

    A module the project declares but mypy cannot find means the
    environment lacks an installed package: the run says nothing about the
    code. A module nobody declares (a stale or mistyped import, a missing
    dependency declaration) is a real finding and is not listed. Returned
    sorted, without repeats.
    """
    declared = _declared_distributions(repo_root)
    gaps: set[str] = set()
    for line in output.splitlines():
        m = _MISSING_MODULE.search(line)
        if m and _is_declared(m["module"], declared):
            gaps.add(m["module"])
    return sorted(gaps)
