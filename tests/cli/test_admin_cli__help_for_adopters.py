# tests/cli/test_admin_cli__help_for_adopters.py
"""#1158 (proof run 3): after `pip install core-runtime`, `core-admin --help`
listed 29 groups, two with internal tracker refs ("#821 Unit 2"), several
citing CORE's own ADRs, and nothing told the offline-capable groups from the
ones that need PostgreSQL, Qdrant or the API.

Proof run 12 (#1517, gap 4): the fix covered only the top-level group help;
`core-admin code audit --help` still showed "F-10.1b", "ADR-085" and "#688".
Every command's help and every option's help is checked now.

Proof run 13 (#1595): the walk skipped the help of nested groups, so
`core-admin coherence seed --help` still cited an ADR. Groups at every level
are checked now."""

from __future__ import annotations

import re
from typing import Any

import click
import typer

from cli import admin_cli


_INTERNAL_REF = re.compile(r"#\d+|\bADR-\d+|\bF-\d+")
OFFLINE_GROUPS = {"project", "code", "law", "decisions", "mcp"}


def _command_help_texts() -> dict[str, str]:
    """Each group's and command's help and each command's options' help,
    keyed by 'group command [option]'."""
    root = typer.main.get_command(admin_cli.app)
    ctx = click.Context(root)
    texts: dict[str, str] = {}

    def walk(cmd: Any, path: list[str]) -> None:
        key = " ".join(path)
        texts[key] = cmd.help or ""
        if hasattr(cmd, "list_commands"):  # Typer's groups are not click.Group
            for name in cmd.list_commands(ctx):
                sub = cmd.get_command(ctx, name)
                if sub is not None:
                    walk(sub, [*path, name])
            return
        for param in cmd.params:
            texts[f"{key} [{param.name}]"] = getattr(param, "help", None) or ""

    walk(root, [])
    return texts


def _groups() -> dict[str, typer.models.TyperInfo]:
    return {g.name: g for g in admin_cli.app.registered_groups}


# ID: 72550481-8ef2-4301-bc2e-f6a95e55b3c9
def test_top_level_group_help_cites_no_internal_refs() -> None:
    found = {
        name: g.typer_instance.info.help
        for name, g in _groups().items()
        if _INTERNAL_REF.search(str(g.typer_instance.info.help or ""))
    }
    assert found == {}


# ID: b8b6d7a8-1a07-44eb-b301-3c50365377da
def test_offline_groups_have_their_own_help_panel() -> None:
    panels = {name: g.rich_help_panel for name, g in _groups().items()}
    offline = {
        name for name, panel in panels.items() if panel == admin_cli.OFFLINE_PANEL
    }
    assert offline == OFFLINE_GROUPS
    assert all(panels[name] for name in panels), "every group is in a panel"


# ID: 5ab68d7b-d0e0-4f32-bd78-9f032bd3cb54
def test_command_and_option_help_cites_no_internal_refs() -> None:
    texts = _command_help_texts()
    assert len(texts) > 100, "the walk reaches every command"
    found = {k: _INTERNAL_REF.findall(t) for k, t in texts.items()}
    assert {k: v for k, v in found.items() if v} == {}
