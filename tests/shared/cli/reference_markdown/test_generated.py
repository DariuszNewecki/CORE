from __future__ import annotations

from unittest.mock import patch

from shared.cli.reference_markdown import (
    CORE_ADMIN_PAGE,
    CORE_CLI_PAGE,
    build_reference_pages,
)


# ID: 8cccf767-2934-45af-89ac-0335e4e04604
def test_build_reference_pages() -> None:
    core_admin_root = object()
    core_cli_root = object()
    core_cli = (core_cli_root, "1.2.3")

    with (
        patch(
            "shared.cli.reference_markdown.render_cli_reference",
            side_effect=lambda root, name, intro: f"{name}:{intro}",
        ) as mock_render,
        patch(
            "shared.cli.reference_markdown._core_cli_intro",
            return_value="core-intro",
        ) as mock_intro,
    ):
        pages = build_reference_pages(core_admin_root, core_cli)

    mock_intro.assert_called_once_with("1.2.3")
    assert set(pages) == {CORE_ADMIN_PAGE, CORE_CLI_PAGE}
    assert pages[CORE_CLI_PAGE] == "core:core-intro"
    assert pages[CORE_ADMIN_PAGE].startswith("core-admin:")
    assert mock_render.call_count == 2


import sys
import types
from unittest.mock import MagicMock

from shared.cli.reference_markdown import load_core_cli_tree


# ID: a10164f2-8fa8-4753-a1c2-4d72a3ff409d
def test_load_core_cli_tree():
    fake_app = MagicMock(name="app")
    fake_main = types.ModuleType("core_cli.main")
    fake_main.app = fake_app

    with patch.dict(sys.modules, {"core_cli.main": fake_main}):
        with patch(
            "shared.cli.reference_markdown.importlib.util.find_spec",
            return_value=object(),
        ):
            with patch(
                "shared.cli.reference_markdown.importlib.metadata.version",
                return_value="1.2.3",
            ):
                with patch(
                    "shared.cli.reference_markdown.click_command_for",
                    return_value=fake_app,
                ) as mock_click_command_for:
                    result = load_core_cli_tree()

    assert result is not None
    command_tree, version = result
    assert command_tree is fake_app
    assert version == "1.2.3"
    mock_click_command_for.assert_called_once_with(fake_app)


import typer

from shared.cli.reference_markdown import click_command_for


# ID: 706ba467-092a-424e-99b4-d669bbfe945b
def test_click_command_for():
    app = typer.Typer()

    @app.command()
    # ID: 3eefb464-b78f-41fb-9cc2-72d40ba731ac
    def hello():
        """Say hello."""

    expected = object()
    with patch("typer.main.get_command", return_value=expected) as mock_get_command:
        result = click_command_for(app)

    mock_get_command.assert_called_once_with(app)
    assert result is expected
