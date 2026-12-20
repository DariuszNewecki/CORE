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
