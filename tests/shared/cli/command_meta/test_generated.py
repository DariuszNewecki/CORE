from __future__ import annotations

from shared.cli.command_meta import CommandBehavior


# ID: 21632544-b29f-443e-b9f5-40aea08c1982
def test_CommandBehavior():
    assert CommandBehavior.READ.value == "read"
    assert CommandBehavior.VALIDATE.value == "validate"
    assert CommandBehavior.MUTATE.value == "mutate"
    assert CommandBehavior.TRANSFORM.value == "transform"
