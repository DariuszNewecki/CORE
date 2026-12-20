from __future__ import annotations

from shared.protocols.typer_protocols import TyperAppLike


# ID: a9d9b541-a25b-4bf3-91d3-cea5ab854420
def test_TyperAppLike():
    class _DummyCommand:
        name = "cmd"

    class _DummyGroup:
        name = "grp"

    class _DummyApp:
        def __init__(self):
            self.registered_commands = [_DummyCommand()]
            self.registered_groups = [_DummyGroup()]

    app = _DummyApp()

    # Structural protocol is not @runtime_checkable, so verify conformance
    # by checking the declared attributes exist on the instance.
    assert hasattr(app, "registered_commands")
    assert hasattr(app, "registered_groups")

    # Happy path: attributes are present and accessible as declared by the protocol
    assert isinstance(app.registered_commands, list)
    assert isinstance(app.registered_groups, list)
    assert len(app.registered_commands) == 1
    assert len(app.registered_groups) == 1
    assert app.registered_commands[0].name == "cmd"
    assert app.registered_groups[0].name == "grp"

    # Confirm the protocol declares the expected attribute names
    annotations = getattr(TyperAppLike, "__annotations__", {})
    assert "registered_commands" in annotations
    assert "registered_groups" in annotations


from typing import Any

from shared.protocols.typer_protocols import TyperGroupLike


# ID: 66e0dcb5-518e-4b45-a484-b355e237be51
def test_TyperGroupLike():
    # ID: 35dfccbd-4dd5-4136-bd8b-8f7de2cb5c06
    class FakeTyperGroup:
        name: str | None = "users"
        typer_instance: Any = object()

    group = FakeTyperGroup()
    assert group.name == "users"
    assert group.typer_instance is not None

    annotations = getattr(TyperGroupLike, "__annotations__", {})
    assert "name" in annotations
    assert "typer_instance" in annotations
    assert set(annotations) == {"name", "typer_instance"}



from shared.protocols.typer_protocols import TyperCommandLike


# ID: 57886a90-52b0-4b21-878d-63b1e012a13f
def test_TyperCommandLike():
    class _ConcreteCommand:
        def __init__(self, name: str | None, callback: Any, help: str | None) -> None:
            self.name = name
            self.callback = callback
            self.help = help

    def _cb() -> str:
        return "ok"

    cmd = _ConcreteCommand(name="build", callback=_cb, help="Build the project")

    # TyperCommandLike is not @runtime_checkable, so validate structurally.
    annotations = TyperCommandLike.__annotations__
    for attr in annotations:
        assert hasattr(cmd, attr), f"missing protocol attribute: {attr}"

    assert cmd.name == "build"
    assert cmd.callback is _cb
    assert cmd.help == "Build the project"
    assert cmd.callback() == "ok"
