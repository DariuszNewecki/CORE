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
