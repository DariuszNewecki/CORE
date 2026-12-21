"""Tests for OpenApiCurrentCheck (api.contract_current, ADR-087 D9)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mind.logic.engines.cli_gate.checks.openapi_current import OpenApiCurrentCheck


DOC = "docs/reference/openapi.json"
RENDERED = '{"openapi": "3.1.0"}\n'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    api_main = tmp_path / "src" / "api" / "main.py"
    api_main.parent.mkdir(parents=True)
    api_main.write_text("", encoding="utf-8")
    return tmp_path


def _check(root: Path, imported: str | None = None) -> OpenApiCurrentCheck:
    resolver = MagicMock()
    resolver.repo_root = root
    own = str(root / "src" / "api" / "main.py")
    return OpenApiCurrentCheck(
        path_resolver=resolver,
        render=lambda: (DOC, RENDERED),
        imported_api_main=lambda: own if imported is None else imported,
    )


def _write(root: Path, text: str) -> None:
    target = root / DOC
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_current_contract_passes(repo: Path) -> None:
    _write(repo, RENDERED)
    assert _check(repo).verify([], {}) == []


def test_stale_contract_is_a_finding(repo: Path) -> None:
    _write(repo, '{"openapi": "3.0.0"}\n')
    [finding] = _check(repo).verify([], {})
    assert finding.check_id == "cli_gate.openapi_current"
    assert finding.file_path == DOC
    assert "does not match" in finding.message
    assert "core-admin docs generate --write" in finding.message


def test_missing_contract_is_a_finding(repo: Path) -> None:
    [finding] = _check(repo).verify([], {})
    assert "is missing" in finding.message


def test_other_tree_api_is_not_a_pass(repo: Path, tmp_path_factory) -> None:
    """#965: an API imported from another tree is UNKNOWN, never clean."""
    _write(repo, RENDERED)
    elsewhere = tmp_path_factory.mktemp("other") / "main.py"
    [finding] = _check(repo, imported=str(elsewhere)).verify([], {})
    assert finding.context["finding_type"] == "ENFORCEMENT_UNAVAILABLE"
    assert finding.context["reason"] == "api_not_audited_tree"


def test_tree_without_an_api_has_no_contract(tmp_path: Path) -> None:
    assert _check(tmp_path).verify([], {}) == []


def test_this_repository_contract_is_current() -> None:
    """The live check against CORE's own tree: same result as the CI test."""
    from shared.path_resolver import PathResolver

    root = Path(__file__).resolve().parents[7]
    resolver = PathResolver.from_repo(root)
    assert OpenApiCurrentCheck(path_resolver=resolver).verify([], {}) == []
