from __future__ import annotations

from shared.cli.command_meta import CommandBehavior


# ID: 21632544-b29f-443e-b9f5-40aea08c1982
def test_CommandBehavior():
    assert CommandBehavior.READ.value == "read"
    assert CommandBehavior.VALIDATE.value == "validate"
    assert CommandBehavior.MUTATE.value == "mutate"
    assert CommandBehavior.TRANSFORM.value == "transform"


from shared.cli.command_meta import CommandLayer


# ID: 2b374af9-4e46-4074-ac9b-7156d6272e4c
def test_CommandLayer():
    assert CommandLayer.MIND.value == "mind"
    assert CommandLayer.BODY.value == "body"
    assert CommandLayer.WILL.value == "will"
    assert CommandLayer("mind") is CommandLayer.MIND
    assert isinstance(CommandLayer.BODY, str)


# ID: 796a9236-93dc-4f18-bde6-b1dae9af0791
def test_CommandExposure():
    from shared.cli.command_meta import CommandExposure

    assert CommandExposure.USER_FACING.value == "user-facing"
    assert CommandExposure.GOVERNOR_ONLY.value == "governor-only"
    assert CommandExposure("user-facing") is CommandExposure.USER_FACING
    assert CommandExposure("governor-only") is CommandExposure.GOVERNOR_ONLY
    assert isinstance(CommandExposure.USER_FACING, str)
    assert {m.name for m in CommandExposure} == {"USER_FACING", "GOVERNOR_ONLY"}


from shared.cli.command_meta import CommandMeta


# ID: bc368791-1d71-417c-89e1-b6d365b1e13a
def test_CommandMeta():
    from shared.cli.command_meta import CommandBehavior, CommandExposure, CommandLayer

    meta = CommandMeta(
        canonical_name="inspect.drift.symbol",
        behavior=CommandBehavior.READ,
        layer=CommandLayer.BODY,
        exposure=CommandExposure.USER_FACING,
        summary="Inspect symbol drift",
    )

    assert meta.canonical_name == "inspect.drift.symbol"
    assert meta.summary == "Inspect symbol drift"
    assert meta.category == "inspect"
    assert meta.aliases == []
    assert meta.dangerous is False
    assert meta.experimental is False
    assert meta.requires_approval is False
    assert meta.constitutional_constraints == []


from shared.cli.command_meta import get_command_meta


# ID: e7e562fd-d4e9-4467-93db-3ea47d33eed8
def test_get_command_meta():
    meta = {"name": "build", "description": "Build the project"}

    # ID: c04c36e5-2b23-493a-bc2c-cb39ad3d75cf
    def sample_command():
        return None

    sample_command.__command_meta__ = meta

    result = get_command_meta(sample_command)
    assert result == meta


from shared.cli.command_meta import infer_metadata_from_function


# ID: 0ebf879b-fa0a-40d0-b99f-2e114d3755a6
def test_infer_metadata_from_function():
    # ID: ba673c64-f38d-4d60-a33a-4ce36eb973f4
    def list_widgets():
        """List all available widgets.

        Additional details about listing widgets.
        """

    meta = infer_metadata_from_function(list_widgets, "widgets", group_prefix="will.")

    assert meta.canonical_name == "will.widgets"
    assert meta.summary == "List all available widgets."
    assert meta.entrypoint == "list_widgets"
