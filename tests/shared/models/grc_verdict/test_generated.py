from __future__ import annotations

import shared.models.grc_verdict as grc_verdict


# ID: a975d556-c87d-4541-91f7-709a0b204b8e
def test_RequirementVerdict_is_verdict():
    RequirementVerdict = grc_verdict.RequirementVerdict
    is_verdict_attr = RequirementVerdict.__dict__["is_verdict"]

    # Support both plain methods and property-decorated implementations.
    # ID: 8084b3d7-8935-4234-8dfa-79208e795393
    def evaluate(instance):
        if isinstance(is_verdict_attr, property):
            return is_verdict_attr.fget(instance)
        return is_verdict_attr(instance)

    instance = RequirementVerdict.__new__(RequirementVerdict)

    instance.status = "passed"
    assert evaluate(instance) is True

    instance.status = "needs_human"
    assert evaluate(instance) is False

    instance.status = "unavailable"
    assert evaluate(instance) is False
