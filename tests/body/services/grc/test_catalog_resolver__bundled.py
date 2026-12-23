"""resolve_catalog_root: the catalogs shipped as package data, unless overridden.

ADR-116 D6 (amended 2026-10-03): the public catalogs live once, in
``shared._grc_catalogs``; a source checkout and an installed wheel read the
same copy.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from body.services.grc import catalog_resolver
from shared.infrastructure.bundled_grc_catalogs import bundled_grc_catalogs_dir


def test_bundle_is_present_with_inventory_and_public_tier() -> None:
    bundle = bundled_grc_catalogs_dir()
    assert bundle is not None
    assert (bundle / "inventory.yaml").is_file()
    assert (bundle / "public" / "nist_800_171" / "catalog.yaml").is_file()


def test_default_root_is_the_bundle() -> None:
    assert catalog_resolver.resolve_catalog_root() == bundled_grc_catalogs_dir()
    assert "nist_800_171" in catalog_resolver.discover_published_catalogs()


def test_explicit_root_overrides_the_bundle(tmp_path: Path) -> None:
    assert catalog_resolver.resolve_catalog_root(tmp_path) == tmp_path.resolve()


def test_installation_without_catalogs_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "shared.infrastructure.bundled_grc_catalogs.bundled_grc_catalogs_dir",
        lambda: None,
    )
    with pytest.raises(FileNotFoundError, match="carries no GRC catalogs"):
        catalog_resolver.resolve_catalog_root()
