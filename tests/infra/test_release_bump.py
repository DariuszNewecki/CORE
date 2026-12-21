"""The release tooling picks the version: a patch bump unless the governor asks.

docs/release.md "Which version": `scripts/release_pins.py --bump` raises
X.Y.Z to X.Y.Z+1; `--bump minor` and `--bump major` only on the governor's
explicit request (governor 2026-12-21).
"""

from __future__ import annotations

import importlib.util
import sys
import tomllib
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def _script():
    spec = importlib.util.spec_from_file_location(
        "release_pins", ROOT / "scripts" / "release_pins.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("release_pins", module)
    spec.loader.exec_module(module)
    return module


def test_default_bump_is_patch() -> None:
    rp = _script()
    assert rp.next_version("3.4.0") == "3.4.1"
    assert rp.next_version("3.4.9") == "3.4.10"


def test_minor_and_major_reset_the_lower_parts() -> None:
    rp = _script()
    assert rp.next_version("3.4.2", "minor") == "3.5.0"
    assert rp.next_version("3.4.2", "major") == "4.0.0"


def test_unknown_level_is_refused() -> None:
    with pytest.raises(ValueError):
        _script().next_version("3.4.2", "micro")


def test_set_project_version_changes_only_the_project_version() -> None:
    rp = _script()
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    current = tomllib.loads(text)["project"]["version"]
    bumped = rp.set_project_version(text, rp.next_version(current))
    assert tomllib.loads(bumped)["project"]["version"] == rp.next_version(current)
    changed = [
        (a, b)
        for a, b in zip(text.splitlines(), bumped.splitlines(), strict=True)
        if a != b
    ]
    assert len(changed) == 1


def test_set_project_version_refuses_a_file_without_one() -> None:
    with pytest.raises(ValueError):
        _script().set_project_version('[tool.poetry]\nversion = "1.0.0"\n', "1.0.1")
