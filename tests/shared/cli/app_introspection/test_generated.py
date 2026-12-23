from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.cli.app_introspection import walk_typer_app


# ID: 72f3b649-c9ad-4f1c-ab94-7ce93ec1165a
def test_walk_typer_app():
    # ID: 81edda0c-6888-4c7c-9811-539bcddc88f7
    def hello_cmd():
        """Say hello."""
        pass

    cmd_info = MagicMock()
    cmd_info.name = "hello"
    cmd_info.callback = hello_cmd
    cmd_info.help = "Say hello."
    cmd_info.hidden = False

    group_typer = MagicMock()
    group_typer.registered_commands = []
    group_typer.registered_groups = []

    group_info = MagicMock()
    group_info.name = "sub"
    group_info.typer_instance = group_typer

    app = MagicMock()
    app.registered_commands = [cmd_info]
    app.registered_groups = [group_info]

    fake_meta = MagicMock()
    fake_meta.canonical_name = "hello"
    fake_meta.module = "my.module"
    fake_meta.entrypoint = "hello_cmd"
    fake_meta.summary = "Say hello."
    fake_meta.category = "greeting"
    fake_meta.aliases = []
    fake_meta.dangerous = False
    fake_meta.behavior = MagicMock(value="sync")
    fake_meta.layer = MagicMock(value="core")

    with patch("shared.cli.app_introspection.get_command_meta", return_value=fake_meta):
        results = walk_typer_app(app)

    assert len(results) == 1
    result = results[0]
    assert result["name"] == "hello"
    assert result["module"] == "my.module"
    assert result["entrypoint"] == "hello_cmd"
    assert result["summary"] == "Say hello."
    assert result["category"] == "greeting"
    assert result["has_callback"] is True
    assert result["has_explicit_meta"] is True
    assert result["callback"] is hello_cmd
    assert result["params_list"] == []
