"""The public GRC catalogs ship with the product, from their only copy.

ADR-116 D6 (amended 2026-10-03): the public tier is part of the open product
and ships in the ``core-runtime`` wheel; licensed and internal catalogs never
do. ``src/shared/_grc_catalogs/`` is the only copy.

When a built wheel is present in ``dist/``, its ``shared/_grc_catalogs/``
payload must carry exactly the tracked files.
"""

from __future__ import annotations

import hashlib
import subprocess
import zipfile
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOGS_REL = "src/shared/_grc_catalogs/"
CATALOGS_ROOT = REPO_ROOT / CATALOGS_REL
WHEEL_PREFIX = "shared/_grc_catalogs/"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tracked_manifest() -> dict[str, str]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", CATALOGS_REL],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return {
        p[len(CATALOGS_REL) :]: _sha256((REPO_ROOT / p).read_bytes())
        for p in out.split("\0")
        if p
    }


def _wheel_manifest(wheel: Path) -> dict[str, str]:
    with zipfile.ZipFile(wheel) as zf:
        return {
            name[len(WHEEL_PREFIX) :]: _sha256(zf.read(name))
            for name in zf.namelist()
            if name.startswith(WHEEL_PREFIX) and not name.endswith("/")
        }


def test_corpus_is_tracked_and_importable() -> None:
    tracked = tracked_manifest()
    assert {"__init__.py", "README.md", "inventory.yaml"} <= set(tracked)
    assert any(rel.endswith("/catalog.yaml") for rel in tracked)


def test_corpus_carries_no_licensed_or_internal_tier() -> None:
    tiers = {Path(rel).parts[0] for rel in tracked_manifest() if "/" in rel}
    assert tiers == {"public"}


def test_built_wheel_carries_the_same_manifest() -> None:
    dist = REPO_ROOT / "dist"
    wheels = sorted(dist.glob("core_runtime-*.whl")) if dist.exists() else []
    if not wheels:
        pytest.skip("No core_runtime-*.whl in dist/. Run `poetry build` first.")
    wheel = wheels[-1]
    newest = max(p.stat().st_mtime for p in CATALOGS_ROOT.rglob("*") if p.is_file())
    if wheel.stat().st_mtime < newest:
        pytest.skip(f"{wheel.name} predates the current catalogs. Run `poetry build`.")
    assert _wheel_manifest(wheel) == tracked_manifest()
