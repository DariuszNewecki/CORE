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


from shared.models.grc_verdict import Applicability


# ID: 5ef84e98-766c-4c8a-8096-12516870645e
def test_Applicability():
    assert Applicability.IN_SCOPE.value == "in_scope"
    assert Applicability.OUT_OF_SCOPE.value == "out_of_scope"
    assert Applicability.UNCERTAIN.value == "uncertain"

    assert str(Applicability.IN_SCOPE) == "in_scope"
    assert str(Applicability.OUT_OF_SCOPE) == "out_of_scope"
    assert str(Applicability.UNCERTAIN) == "uncertain"

    assert Applicability("in_scope") is Applicability.IN_SCOPE
    assert Applicability("out_of_scope") is Applicability.OUT_OF_SCOPE
    assert Applicability("uncertain") is Applicability.UNCERTAIN
    assert isinstance(Applicability.IN_SCOPE, str)


from shared.models.grc_verdict import RequirementStatus


# ID: c2fb65df-dfc6-473a-b038-286b83b8dfdd
def test_RequirementStatus():
    assert RequirementStatus.SATISFIED.value == "satisfied"
    assert str(RequirementStatus.SATISFIED) == "satisfied"
    assert RequirementStatus.NOT_COVERED.value == "not_covered"
    assert str(RequirementStatus.NOT_COVERED) == "not_covered"
    assert (
        RequirementStatus("covered_unauthoritatively")
        is RequirementStatus.COVERED_UNAUTHORITATIVELY
    )
    assert RequirementStatus.UNAVAILABLE.value == "unavailable"
