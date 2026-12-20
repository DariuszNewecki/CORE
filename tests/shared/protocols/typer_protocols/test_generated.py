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
