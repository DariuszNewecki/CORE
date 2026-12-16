"""The MCP registry listing (server.json) matches the package it lists.

The registry runs a PyPI server as ``uvx <identifier>==<version>
<packageArguments>``, so the package must have a command named after
itself (``core-runtime``, the same CLI as ``core-admin``), and server.json
must name the version pyproject releases.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import typer


ROOT = Path(__file__).resolve().parents[2]


def _project() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]


def _server() -> dict:
    return json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_server_json_versions_equal_the_pyproject_version() -> None:
    version = _project()["version"]
    server = _server()
    assert server["version"] == version
    assert [p["version"] for p in server["packages"]] == [version]


def test_server_json_lists_this_package_by_its_own_name() -> None:
    (package,) = _server()["packages"]
    assert package["registryType"] == "pypi"
    assert package["identifier"] == _project()["name"] == "core-runtime"
    assert package["runtimeHint"] == "uvx"
    assert [a["value"] for a in package["packageArguments"]] == ["mcp", "run"]


def test_core_runtime_and_core_admin_start_the_same_cli() -> None:
    scripts = _project()["scripts"]
    assert scripts["core-runtime"] == scripts["core-admin"] == "cli.admin_cli:app"


def test_the_listed_command_exists() -> None:
    from cli.admin_cli import app

    cli = typer.main.get_command(app)
    assert "run" in cli.commands["mcp"].commands
