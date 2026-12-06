# tests/cli/resources/promote/test_propose_needs_database.py
"""#1522: `promote propose` run by hand, without DATABASE_URL, published a
false "Needs the governor: CORE could not read its open findings" line in the
promotion description (#1521). It now refuses before reading anything or
touching GitHub."""

from __future__ import annotations

import pytest
import typer
from typer.testing import CliRunner

from cli.resources.promote import propose
from cli.resources.promote.hub import app


def _no_call(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("must not run without a database")


@pytest.mark.parametrize("args", [["propose"], ["propose", "--dry-run"]])
# ID: 61b1ba26-2c76-4c3b-8574-7e77f903c708
def test_propose_refuses_without_database_url(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.setattr(propose.settings, "DATABASE_URL", None)
    monkeypatch.setattr(propose.settings, "CORE_GITHUB_TOKEN", "token")
    monkeypatch.setattr(propose, "open_alarms", _no_call)
    monkeypatch.setattr(propose, "build_proposal", _no_call)
    monkeypatch.setattr(propose, "publish", _no_call)

    cli = typer.Typer()
    cli.add_typer(app, name="promote")  # as admin_cli mounts it
    result = CliRunner().invoke(cli, ["promote", *args])

    assert result.exit_code == 1
    assert "DATABASE_URL" in result.output
    assert "Nothing was proposed" in result.output
